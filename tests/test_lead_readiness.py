"""The owner sees the worker pool. Lead service requests always use default."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import api_product
import client
from ledger import DEFAULT_ACCOUNT, Ledger
import server


class LeadReadinessTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.now = 1000
        with patch.dict('os.environ', OMATION_MEMORY_WRITER='off'):
            state = Path(home.name).resolve() / 'gateway'
            server.private(state)
            self.db = Ledger(state / 'jobs.sqlite3', create=True,
                             clock=lambda: self.now, accounts=(DEFAULT_ACCOUNT, 'secondary'))
        self.activity = server.connection_status(self.db)
        self.mcp = client.MCP(lead=True, db=self.db)

    def ready(self):
        reply = self.mcp.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                 'params': {'name': 'bird_ready', 'arguments': {}}})
        return reply['result']['structuredContent']

    def report(self, account):
        self.activity.observe('report', {'state': 'completed', 'replay': False}, account)

    def test_secondary_only_is_live_for_owner_but_not_lead(self):
        self.report('secondary')
        owner = api_product.readiness(self.db)
        self.assertTrue(owner['ready'])
        self.assertEqual(owner['ready_accounts'], ['secondary'])
        self.assertEqual(owner['reply_seen_at'], self.now)
        lead = self.ready()
        self.assertFalse(lead['ready'])
        self.assertFalse(lead['provider_live_verified'])
        self.assertIsNone(lead['reply_seen_at'])
        self.assertEqual(lead['code'], 'connector_requires_worker')
        self.assertEqual(lead['hint'], api_product.SESSION_HELP['connector_requires_worker'])

    def test_secondary_cannot_refresh_default_reply_or_override_pause(self):
        self.activity.observe('reserve', {}, DEFAULT_ACCOUNT)
        self.assertTrue(self.ready()['ready'])
        self.assertFalse(self.ready()['provider_live_verified'])
        self.report(DEFAULT_ACCOUNT)
        first = self.now
        self.now += api_product.WORKER_FRESH_SECONDS + 1
        self.report('secondary')
        lead = self.ready()
        self.assertFalse(lead['ready'])
        self.assertTrue(lead['provider_live_verified'])
        self.assertEqual(lead['reply_seen_at'], first)
        self.assertEqual(api_product.readiness(self.db)['reply_seen_at'], self.now)
        self.db.account_control(DEFAULT_ACCOUNT, True)
        paused = self.ready()
        self.assertEqual(paused['code'], 'manual')
        self.assertEqual(paused['hint'], server.HINTS['manual'])
        self.assertTrue(api_product.readiness(self.db)['ready'])

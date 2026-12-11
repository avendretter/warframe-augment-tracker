import os
import re
import unittest
from unittest.mock import patch

from tracker import create_app
from tracker.access import _sessions


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"TRACKER_ACCESS_SECRET": "a" * 40, "TRACKER_COOKIE_SECURE": "false"})
        self.env.start()
        self.addCleanup(self.env.stop)
        for name in ("init_db", "seed_mods", "load_latest_prices"):
            p = patch("tracker." + name)
            p.start()
            self.addCleanup(p.stop)
        self.app = create_app()
        self.app.testing = True
        self.client = self.app.test_client()
        _sessions.clear()

    def login(self):
        page = self.client.get('/login')
        csrf = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
        return self.client.post('/login', data={"secret": "a" * 40, "csrf": csrf})

    def test_denies_all_operator_routes_before_side_effects(self):
        with patch('tracker.routes.create_order') as create, patch('tracker.routes.restore_session') as restore:
            for method, path in [('get', '/api/wfm/status'), ('get', '/api/wfm/orders'), ('get', '/api/debug'), ('get', '/api/settings/threshold'), ('post', '/api/wfm/order'), ('delete', '/api/wfm/order/1'), ('post', '/api/wfm/order/1/visible'), ('post', '/api/refresh')]:
                self.assertEqual(getattr(self.client, method)(path).status_code, 401)
            self.assertEqual(self.client.get('/debug').status_code, 302)
            create.assert_not_called()
            restore.assert_not_called()

    def test_login_csrf_session_rotation_and_actions(self):
        self.assertEqual(self.client.post('/login', data={'secret': 'a' * 40}).status_code, 403)
        self.assertEqual(self.login().status_code, 302)
        self.app.before_request_funcs[None] = self.app.before_request_funcs[None][:1]
        with patch('tracker.routes.create_order', return_value={'success': True}) as create:
            page = self.client.get('/')
            csrf = re.search(rb'name="csrf-token" content="([^"]+)', page.data).group(1).decode()
            self.assertEqual(self.client.post('/api/wfm/order', json={'slug': 'x', 'platinum': 1}).status_code, 403)
            self.assertEqual(self.client.delete('/api/wfm/order/1').status_code, 403)
            self.assertEqual(self.client.post('/api/wfm/order', json={'slug': 'x', 'platinum': 1}, headers={'X-CSRF-Token': csrf}).status_code, 200)
            create.assert_called_once()

    def test_invalid_secret_and_cookie(self):
        self.client.set_cookie('tracker_session', 'invalid')
        self.assertEqual(self.client.get('/api/debug').status_code, 401)
        page = self.client.get('/login')
        csrf = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
        self.assertEqual(self.client.post('/login', data={'secret': 'wrong', 'csrf': csrf}).status_code, 401)
        self.assertEqual(self.client.get('/api/debug').status_code, 401)

    def test_configuration(self):
        from tracker.access import configure_access
        from flask import Flask
        for value in ('short', 'x' * 1025):
            with patch.dict(os.environ, {'TRACKER_ACCESS_SECRET': value}):
                with self.assertRaises(RuntimeError):
                    configure_access(Flask(__name__))
        with patch.dict(os.environ, {'TRACKER_ACCESS_SECRET': 'a' * 40, 'TRACKER_COOKIE_SECURE': 'bad'}):
            with self.assertRaises(RuntimeError):
                configure_access(Flask(__name__))

    def test_optional_secret_allows_access_but_requires_csrf(self):
        from tracker.access import configure_access
        with patch.dict(os.environ, {'TRACKER_ACCESS_SECRET': ''}):
            configure_access(self.app)
        self.app.before_request_funcs[None] = self.app.before_request_funcs[None][:1]
        with patch('tracker.routes.create_order', return_value={'success': True}) as create:
            self.assertEqual(self.client.post('/api/wfm/order', json={'slug': 'x', 'platinum': 1}).status_code, 403)
            page = self.client.get('/')
            self.assertEqual(page.status_code, 200)
            csrf = re.search(rb'name="csrf-token" content="([^"]+)', page.data).group(1).decode()
            self.assertEqual(self.client.post('/api/wfm/order', json={'slug': 'x', 'platinum': 1}, headers={'X-CSRF-Token': csrf}).status_code, 200)
            self.assertEqual(self.client.get('/login').status_code, 302)
            create.assert_called_once()

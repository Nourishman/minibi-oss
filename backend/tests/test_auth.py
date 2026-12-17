import os
import secrets
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import User
from app.routers import auth
from app.services.auth import create_token, decode_token, verify_password
from app.utils import crypto


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(bind=engine)
        self.enterContext(patch.object(auth, "SessionLocal", self.sessions))
        self.enterContext(patch.dict(os.environ, MINIBI_ADMIN_PASSWORD="", JWT_SECRET=""))
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(crypto, "SECRET_FILE", Path(folder) / ".secret.key"))

    def test_non_interactive_start_requires_password(self):
        with patch.object(auth.sys, "stdin", None), self.assertRaisesRegex(RuntimeError, "MINIBI_ADMIN_PASSWORD"):
            auth.ensure_admin()
        with self.sessions() as db:
            self.assertEqual(db.query(User).count(), 0)

    def test_reject_short_password(self):
        os.environ["MINIBI_ADMIN_PASSWORD"] = secrets.token_hex(3)
        with self.assertRaisesRegex(RuntimeError, "12"):
            auth.ensure_admin()

    def test_interactive_setup_and_restart(self):
        password = secrets.token_urlsafe(24)
        with patch.object(auth.sys, "stdin") as terminal, patch.object(auth, "getpass", return_value=password):
            terminal.isatty.return_value = True
            auth.ensure_admin()
        os.environ["MINIBI_ADMIN_PASSWORD"] = secrets.token_urlsafe(24)
        auth.ensure_admin()
        with self.sessions() as db:
            user = db.query(User).one()
            self.assertTrue(user.is_super)
            self.assertTrue(verify_password(password, user.password_hash))

    def test_login_then_encrypt_credentials(self):
        os.environ["MINIBI_ADMIN_PASSWORD"] = secrets.token_urlsafe(24)
        auth.ensure_admin()
        with self.sessions() as db:
            user = db.query(User).one()
            token = create_token(user)
            value = secrets.token_urlsafe(24)
            self.assertEqual(crypto.decrypt(crypto.encrypt(value)), value)
            self.assertEqual(decode_token(token)["sub"], str(user.id))

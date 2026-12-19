import unittest
from unittest.mock import patch

from app import create_app
from models import db, User


class AuthConfig:
    SECRET_KEY = 'test-secret'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = 'static/uploads'
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}


class OrganizationLoginTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(AuthConfig)
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def test_existing_mixed_case_organization_email_can_log_in(self):
        with self.app.app_context():
            user = User(
                email='Receiver.NGO@Example.com',
                full_name='Receiver NGO',
                phone='1234567890',
                role='organization',
            )
            user.set_password('valid-password')
            db.session.add(user)
            db.session.commit()
            user_id = user.id

        response = self.client.post('/login', data={
            'email': 'receiver.ngo@example.com',
            'password': 'valid-password',
        })

        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session['user_id'], user_id)
            self.assertEqual(session['user_role'], 'organization')

    def test_organization_registration_normalizes_email_and_rejects_case_variant_duplicate(self):
        registration = {
            'role': 'organization',
            'full_name': 'Receiver NGO',
            'email': 'Receiver.NGO@Example.com',
            'phone': '1234567890',
            'password': 'valid-password',
            'org_name': 'Receiver NGO',
            'org_type': 'orphanage',
            'registration_no': 'TEST-001',
            'address': 'Main Street',
            'city': 'Bagalkote',
        }
        with patch('app.send_registration_otp') as send_otp:
            response = self.client.post('/register/send-otp', json={
                'email': registration['email']
            })
            self.assertEqual(response.status_code, 200)
            otp = send_otp.call_args.args[2]

        invalid_response = self.client.post('/register/verify-otp', json={
            'email': registration['email'],
            'otp': '000000' if otp != '000000' else '000001',
        })
        self.assertEqual(invalid_response.status_code, 400)

        verify_response = self.client.post('/register/verify-otp', json={
            'email': registration['email'],
            'otp': otp,
        })
        self.assertEqual(verify_response.status_code, 200)

        response = self.client.post('/register', data=registration)
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            user = User.query.one()
            self.assertEqual(user.email, 'receiver.ngo@example.com')

        registration['email'] = 'receiver.ngo@example.COM'
        with patch('app.send_registration_otp') as send_otp:
            response = self.client.post('/register/send-otp', json={
                'email': registration['email']
            })

        self.assertEqual(response.status_code, 409)
        send_otp.assert_not_called()
        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)

    def test_registration_is_rejected_without_verified_email(self):
        response = self.client.post('/register', data={
            'role': 'donor',
            'full_name': 'New Donor',
            'email': 'new.donor@example.com',
            'phone': '1234567890',
            'password': 'valid-password',
            'address': 'Main Street',
            'city': 'Bagalkote',
        })

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 0)

    def test_expired_registration_otp_cannot_verify_email(self):
        email = 'new.donor@example.com'
        with patch('app.send_registration_otp'):
            response = self.client.post('/register/send-otp', json={'email': email})
        self.assertEqual(response.status_code, 200)

        with self.client.session_transaction() as session:
            session['registration_otp_expires_at'] = 0

        response = self.client.post('/register/verify-otp', json={
            'email': email,
            'otp': '123456',
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn('expired', response.get_json()['error'])

    def test_registration_otp_explains_missing_smtp_configuration(self):
        response = self.client.post('/register/send-otp', json={
            'email': 'new.donor@example.com',
        })

        self.assertEqual(response.status_code, 503)
        self.assertIn('.env', response.get_json()['error'])


if __name__ == '__main__':
    unittest.main()

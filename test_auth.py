import unittest
from unittest.mock import patch

from app import create_app
from models import db, User, Donation


class AuthConfig:
    SECRET_KEY = 'test-secret'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = 'static/uploads'
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}


class AdminAuthConfig(AuthConfig):
    ADMIN_EMAIL = 'owner@example.com'
    ADMIN_PASSWORD = 'private-admin-password'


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

    def test_public_registration_cannot_create_an_admin(self):
        response = self.client.post('/register', data={
            'role': 'admin',
            'full_name': 'Unexpected Admin',
            'email': 'unexpected-admin@example.com',
            'phone': '1234567890',
            'password': 'valid-password',
        })

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 0)

    def test_login_page_does_not_expose_demo_credentials(self):
        response = self.client.get('/login')

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b'Quick Demo Login', response.data)
        self.assertNotIn(b'admin123', response.data)
        self.assertNotIn(b'fillCredentials', response.data)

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


class AdminAccessTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(AdminAuthConfig)
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def test_only_configured_admin_can_log_in_and_open_admin_routes(self):
        with self.app.app_context():
            configured_admin = User.query.one()
            self.assertEqual(configured_admin.email, 'owner@example.com')
            configured_admin_id = configured_admin.id

            legacy_admin = User(
                email='admin@shareandreuse.org',
                full_name='Legacy Admin',
                phone='1234567890',
                role='admin',
            )
            legacy_admin.set_password('admin123')
            db.session.add(legacy_admin)
            db.session.commit()
            legacy_admin_id = legacy_admin.id

            donor = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='1234567890',
                role='donor',
            )
            donor.set_password('valid-password')
            db.session.add(donor)
            db.session.flush()
            donation = Donation(
                donor_id=donor.id,
                title='Food donation',
                category='food',
                description='Fresh food',
                quantity=10,
                quantity_unit='kg',
                pickup_address='Main Street',
                status='available',
                verification_pin='4821',
            )
            db.session.add(donation)
            db.session.commit()
            donation_id = donation.id

        rejected = self.client.post('/login', data={
            'email': 'admin@shareandreuse.org',
            'password': 'admin123',
        })
        self.assertEqual(rejected.status_code, 200)
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id', session)
            session['user_id'] = legacy_admin_id
            session['user_role'] = 'admin'

        denied = self.client.get('/admin/dashboard')
        self.assertEqual(denied.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session['user_id'], legacy_admin_id)

        denied_cancel = self.client.post(
            f'/donor/donation/{donation_id}/cancel'
        )
        self.assertEqual(denied_cancel.status_code, 302)
        with self.app.app_context():
            self.assertEqual(
                Donation.query.get(donation_id).status,
                'available',
            )

        home = self.client.get('/')
        self.assertNotIn(b'Admin Console', home.data)
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id', session)

        accepted = self.client.post('/login', data={
            'email': 'owner@example.com',
            'password': 'private-admin-password',
        })
        self.assertEqual(accepted.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session['user_id'], configured_admin_id)

        dashboard = self.client.get('/admin/dashboard')
        self.assertEqual(dashboard.status_code, 200)


if __name__ == '__main__':
    unittest.main()

import unittest
import smtplib
from unittest.mock import MagicMock, patch

from app import create_app, send_password_reset_otp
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

    def test_login_ignores_external_next_url(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('valid-password')
            db.session.add(user)
            db.session.commit()

        response = self.client.post(
            '/login?next=https://example.com/phishing',
            data={'email': 'donor@example.com', 'password': 'valid-password'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers['Location'].endswith('/donor/dashboard'))
        self.assertNotIn('example.com', response.headers['Location'])

    def test_deactivated_account_session_is_cleared(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('valid-password')
            db.session.add(user)
            db.session.commit()
            user_id = user.id

        with self.client.session_transaction() as session:
            session['user_id'] = user_id

        with self.app.app_context():
            User.query.get(user_id).is_active = False
            db.session.commit()

        response = self.client.get('/history')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id', session)

    def test_donation_rejects_invalid_quantity_without_creating_listing(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('valid-password')
            db.session.add(user)
            db.session.commit()
            user_id = user.id

        with self.client.session_transaction() as session:
            session['user_id'] = user_id
            session['user_role'] = 'donor'

        response = self.client.post('/donor/create-donation', data={
            'category': 'food',
            'title': 'Cooked meals',
            'description': 'Fresh meals for pickup',
            'quantity': 'not-a-number',
            'pickup_address': 'Main Street',
            'city': 'Bagalkote',
        }, follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'valid quantity greater than zero', response.data)
        with self.app.app_context():
            self.assertEqual(Donation.query.count(), 0)

    def test_public_donation_detail_hides_exact_pickup_location(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('valid-password')
            db.session.add(user)
            db.session.flush()
            donation = Donation(
                donor_id=user.id,
                title='Prepared food donation',
                category='food',
                description='Fresh food',
                quantity=10,
                quantity_unit='kg',
                pickup_address='Private House 123',
                city='Bagalkote',
                status='available',
                verification_pin='4821',
            )
            db.session.add(donation)
            db.session.commit()
            donation_id = donation.id

        response = self.client.get(f'/donation/{donation_id}')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Bagalkote', response.data)
        self.assertNotIn(b'Private House 123', response.data)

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

    def test_registration_resend_rate_limit_returns_retry_after(self):
        with patch('app.send_registration_otp') as send_otp:
            first_response = self.client.post('/register/send-otp', json={
                'email': 'new.donor@example.com',
            })
            second_response = self.client.post('/register/send-otp', json={
                'email': 'new.donor@example.com',
            })

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 429)
        self.assertEqual(second_response.headers['Retry-After'], '60')
        self.assertIn(b'Please wait 60 seconds', second_response.data)
        send_otp.assert_called_once()

    def test_failed_registration_delivery_does_not_start_resend_cooldown(self):
        with patch(
            'app.send_registration_otp',
            side_effect=smtplib.SMTPServerDisconnected('temporary disconnect'),
        ):
            response = self.client.post('/register/send-otp', json={
                'email': 'new.donor@example.com',
            })

        self.assertEqual(response.status_code, 503)
        with self.client.session_transaction() as session:
            self.assertNotIn('registration_otp_last_sent_at', session)

    def test_old_unconfirmed_registration_session_can_retry_immediately(self):
        with self.client.session_transaction() as session:
            session['registration_otp_last_sent_at'] = 9999999999
            session['registration_otp_email'] = 'new.donor@example.com'

        with patch('app.send_registration_otp') as send_otp:
            response = self.client.post('/register/send-otp', json={
                'email': 'new.donor@example.com',
            })

        self.assertEqual(response.status_code, 200)
        send_otp.assert_called_once()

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
        self.assertIn(b'toggle-login-password', response.data)
        self.assertIn(b'Show password', response.data)

    def test_password_reset_otp_is_emailed_and_verifies_account_control(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('old-password')
            db.session.add(user)
            db.session.commit()

        with patch('app.send_password_reset_otp') as send_reset:
            response = self.client.post(
                '/forgot-password',
                data={'email': 'DONOR@example.com'},
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'reset code has been sent', response.data)
        self.assertIn(b'name="otp"', response.data)
        self.assertNotIn(b'/reset-password/', response.data)
        send_reset.assert_called_once()
        sent_email, otp = send_reset.call_args.args[1:]
        self.assertEqual(sent_email, 'donor@example.com')
        self.assertRegex(otp, r'^\d{6}$')

        response = self.client.post('/reset-password', data={
            'otp': otp,
            'password': 'new-password',
            'confirm_password': 'new-password',
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Password updated', response.data)
        with self.app.app_context():
            user = User.query.one()
            self.assertTrue(user.check_password('new-password'))

    def test_password_reset_does_not_send_code_when_email_delivery_fails(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('old-password')
            db.session.add(user)
            db.session.commit()

        with patch(
            'app.send_password_reset_otp',
            side_effect=RuntimeError('SMTP configuration is incomplete.'),
        ):
            response = self.client.post(
                '/forgot-password',
                data={'email': 'donor@example.com'},
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'could not send a password reset code', response.data)
        self.assertNotIn(b'/reset-password/', response.data)

    def test_password_reset_code_rejects_invalid_and_expired_values(self):
        with self.app.app_context():
            user = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            user.set_password('old-password')
            db.session.add(user)
            db.session.commit()

        with patch('app.send_password_reset_otp') as send_reset:
            self.client.post('/forgot-password', data={
                'email': 'donor@example.com',
            })
        otp = send_reset.call_args.args[2]
        wrong_otp = '000000' if otp != '000000' else '000001'
        response = self.client.post('/reset-password', data={
            'otp': wrong_otp,
            'password': 'new-password',
            'confirm_password': 'new-password',
        }, follow_redirects=True)
        self.assertIn(b'reset code is incorrect', response.data)

        with self.client.session_transaction() as session:
            session['password_reset_otp_expires_at'] = 0
        response = self.client.post('/reset-password', data={
            'otp': otp,
            'password': 'new-password',
            'confirm_password': 'new-password',
        }, follow_redirects=True)
        self.assertIn(b'reset code has expired', response.data)
        with self.app.app_context():
            self.assertTrue(User.query.one().check_password('old-password'))

    def test_password_reset_code_email_contains_the_one_time_code(self):
        self.app.config.update({
            'SMTP_HOST': 'smtp.example.com',
            'SMTP_PORT': 587,
            'SMTP_USERNAME': 'sender@example.com',
            'SMTP_PASSWORD': 'test-smtp-password',
            'SMTP_FROM': 'sender@example.com',
            'SMTP_USE_TLS': True,
            'SMTP_USE_SSL': False,
        })
        smtp_client = MagicMock()
        smtp_server = smtp_client.__enter__.return_value
        otp = '012345'

        with patch('app.smtplib.SMTP', return_value=smtp_client) as smtp:
            send_password_reset_otp(
                self.app,
                'donor@example.com',
                otp,
            )

        smtp.assert_called_once()
        smtp_server.send_message.assert_called_once()
        message = smtp_server.send_message.call_args.args[0]
        self.assertEqual(message['To'], 'donor@example.com')
        self.assertIn(otp, message.get_content())
        self.assertIn('expires in 10 minutes', message.get_content())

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

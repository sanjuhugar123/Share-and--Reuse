import unittest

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
        response = self.client.post('/register', data=registration)
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            user = User.query.one()
            self.assertEqual(user.email, 'receiver.ngo@example.com')

        registration['email'] = 'receiver.ngo@example.COM'
        response = self.client.post('/register', data=registration)

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)


if __name__ == '__main__':
    unittest.main()

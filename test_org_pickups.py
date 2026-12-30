import unittest

from app import create_app
from models import db, Donation, DonationAssignment, Organization, User


class PickupConfig:
    SECRET_KEY = 'test-secret'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = 'static/uploads'
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}


class OrganizationPickupTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(PickupConfig)
        self.client = self.app.test_client()

        with self.app.app_context():
            org_user = User(
                email='receiver@example.com',
                full_name='Receiver NGO',
                phone='1234567890',
                role='organization',
            )
            org_user.set_password('valid-password')
            db.session.add(org_user)
            db.session.flush()
            self.org = Organization(
                user_id=org_user.id,
                org_name='Receiver NGO',
                org_type='ngo',
                registration_no='TEST-001',
            )
            db.session.add(self.org)
            db.session.flush()
            donor = User(
                email='donor@example.com',
                full_name='Local Donor',
                phone='9876543210',
                role='donor',
            )
            donor.set_password('valid-password')
            db.session.add(donor)
            db.session.flush()
            donation = Donation(
                donor_id=donor.id,
                title='Prepared food donation',
                category='food',
                description='Fresh food',
                quantity=10,
                quantity_unit='kg',
                pickup_address='Main Street',
                status='accepted',
                verification_pin='4821',
            )
            db.session.add(donation)
            db.session.flush()
            self.assignment = DonationAssignment(
                donation_id=donation.id,
                organization_id=self.org.id,
                status='accepted',
            )
            db.session.add(self.assignment)
            db.session.commit()
            self.assignment_id = self.assignment.id

        response = self.client.post('/login', data={
            'email': 'receiver@example.com',
            'password': 'valid-password',
        })
        self.assertEqual(response.status_code, 302)

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def test_active_pickups_page_and_otp_status_flow(self):
        response = self.client.get('/organization/active-pickups')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Prepared food donation', response.data)

        response = self.client.post(
            f'/organization/update-pickup-status/{self.assignment_id}',
            data={'status': 'in_transit'},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            assignment = db.session.get(DonationAssignment, self.assignment_id)
            self.assertEqual(assignment.status, 'in_transit')
            self.assertEqual(assignment.donation.status, 'in_transit')

        response = self.client.post(
            f'/organization/update-pickup-status/{self.assignment_id}',
            data={'status': 'completed', 'verification_pin': '0000'},
            follow_redirects=True,
        )
        self.assertIn(b'Incorrect Verification PIN', response.data)

        response = self.client.post(
            f'/organization/update-pickup-status/{self.assignment_id}',
            data={'status': 'completed', 'verification_pin': '4821'},
            follow_redirects=True,
        )
        self.assertIn(b'Donation verified and marked completed', response.data)
        with self.app.app_context():
            assignment = db.session.get(DonationAssignment, self.assignment_id)
            self.assertEqual(assignment.status, 'completed')
            self.assertIsNotNone(assignment.actual_pickup_time)
            self.assertEqual(assignment.donation.status, 'completed')
            self.assertIsNotNone(assignment.donation.completed_at)

    def test_organization_cannot_update_another_organizations_pickup(self):
        with self.app.app_context():
            other_user = User(
                email='other@example.com',
                full_name='Other NGO',
                phone='1111111111',
                role='organization',
            )
            other_user.set_password('other-password')
            db.session.add(other_user)
            db.session.flush()
            db.session.add(Organization(
                user_id=other_user.id,
                org_name='Other NGO',
                org_type='ngo',
                registration_no='TEST-002',
            ))
            db.session.commit()

        self.client.get('/logout')
        self.client.post('/login', data={
            'email': 'other@example.com',
            'password': 'other-password',
        })
        response = self.client.post(
            f'/organization/update-pickup-status/{self.assignment_id}',
            data={'status': 'in_transit'},
        )
        self.assertEqual(response.status_code, 404)


if __name__ == '__main__':
    unittest.main()

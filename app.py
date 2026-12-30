import csv
import io
from sqlalchemy import and_, func
from flask import Response
import hashlib
import hmac
import math
import os
import ssl
import random
import secrets
import smtplib
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    session, jsonify, current_app, send_from_directory
)
from werkzeug.utils import secure_filename
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import json
import re
import urllib.request
import urllib.error
from urllib.parse import urljoin, urlsplit

from config import Config, LocalConfig
from models import (
    db, User, Organization, Donation, FoodDetail,
    ClothesDetail, DonationAssignment, DonationRequest, ReportFeedback
)
from matching import (
    haversine_distance, estimate_transit_time_minutes,
    find_matching_organizations
)


def infer_quantity_unit(title, category='food'):
    """Choose a sensible display unit from a donation title."""
    title = (title or '').lower()
    rules = [
        ('servings', r'\b(servings?|meals?|lunch|dinner|breakfast|plates?)\b'),
        ('litre', r'\b(milk|water|juice|oil|ghee|curd|yogurt|yoghurt|buttermilk|litres?|liters?|ml)\b'),
        ('pieces', r'\b(eggs?|breads?|loaves?|rotis?|chapatis?|naan|naans|parathas?|tortillas?|dosas?|idlis?|samosas?|vadas?|pizzas?|sandwiches?|bananas?|apples?|oranges?|pieces?|items?|garments?|clothes?|shirts?|sarees?|blankets?|shoes?)\b'),
        ('boxes', r'\b(box(?:es)?|bags?|packets?|packs?|cartons?|crates?)\b'),
        ('kg', r'\b(rice|wheat|flour|atta|dal|lentils?|sugar|salt|potatoes?|onions?|tomatoes?|vegetables?|fruits?|grains?|kg|kilograms?)\b'),
    ]
    for unit, pattern in rules:
        if re.search(pattern, title):
            return unit
    return 'pieces' if category == 'clothes' else 'kg'


def get_donor_of_month():
    """Return the most active completed donor for the current calendar month."""
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)
    if now.month == 12:
        month_end = datetime(now.year + 1, 1, 1)
    else:
        month_end = datetime(now.year, now.month + 1, 1)

    return (
        db.session.query(
            User,
            func.count(Donation.id).label('donation_count')
        )
        .join(Donation, Donation.donor_id == User.id)
        .filter(
            Donation.status == 'completed',
            Donation.completed_at.isnot(None),
            Donation.completed_at >= month_start,
            Donation.completed_at < month_end,
        )
        .group_by(User.id)
        .order_by(func.count(Donation.id).desc(), User.full_name.asc())
        .first()
    )


def provision_configured_admin(app):
    admin_email = (app.config.get('ADMIN_EMAIL') or '').strip().lower()
    admin_password = app.config.get('ADMIN_PASSWORD')

    if not admin_email and not admin_password:
        return
    if not admin_email or not admin_password:
        raise RuntimeError(
            'Set both ADMIN_EMAIL and ADMIN_PASSWORD to enable admin access.'
        )
    if len(admin_password) < 12:
        raise RuntimeError('ADMIN_PASSWORD must be at least 12 characters long.')

    matching_users = User.query.filter(
        db.func.lower(User.email) == admin_email
    ).all()
    if len(matching_users) > 1:
        raise RuntimeError(
            'ADMIN_EMAIL matches multiple accounts; resolve duplicate emails first.'
        )

    admin = matching_users[0] if matching_users else None
    if admin and admin.role != 'admin':
        raise RuntimeError(
            'ADMIN_EMAIL already belongs to a non-admin account.'
        )

    if not admin:
        admin = User(
            email=admin_email,
            full_name=app.config.get('ADMIN_NAME') or 'System Administrator',
            phone=app.config.get('ADMIN_PHONE') or '',
            role='admin',
            is_active=True,
        )
        db.session.add(admin)

    admin.set_password(admin_password)
    db.session.commit()



def send_registration_otp(app, email, otp):
    """
    Send registration OTP using Brevo SMTP.
    Uses STARTTLS on port 587.
    """

    smtp_host = app.config.get('SMTP_HOST')
    smtp_port = int(app.config.get('SMTP_PORT', 587))
    smtp_username = app.config.get('SMTP_USERNAME')
    smtp_password = app.config.get('SMTP_PASSWORD')
    smtp_sender = app.config.get('SMTP_FROM') or smtp_username

    smtp_use_tls = app.config.get('SMTP_USE_TLS', True)
    smtp_use_ssl = app.config.get('SMTP_USE_SSL', False)
    smtp_timeout = int(app.config.get('SMTP_TIMEOUT', 30))

    # Validate configuration
    if not all([
        smtp_host,
        smtp_username,
        smtp_password,
        smtp_sender
    ]):
        raise RuntimeError(
            'SMTP configuration is incomplete. '
            'Check SMTP_HOST, SMTP_USERNAME, '
            'SMTP_PASSWORD and SMTP_FROM.'
        )

    if smtp_use_tls and smtp_use_ssl:
        raise RuntimeError(
            'SMTP TLS and SSL cannot both be enabled.'
        )

    if smtp_use_tls and smtp_port != 587:
        raise RuntimeError(
            'STARTTLS requires SMTP port 587.'
        )

    if smtp_use_ssl and smtp_port != 465:
        raise RuntimeError(
            'SMTP SSL requires port 465.'
        )

    if not smtp_use_tls and not smtp_use_ssl:
        raise RuntimeError(
            'Enable SMTP TLS or SSL for Brevo.'
        )

    # Create OTP email
    message = EmailMessage()
    message['Subject'] = 'Your Share & Reuse verification code'
    message['From'] = smtp_sender
    message['To'] = email

    message.set_content(
        f'Your Share & Reuse registration '
        f'verification code is {otp}. '
        'It expires in 10 minutes. '
        'If you did not request this code, '
        'you can ignore this email.'
    )

    context = ssl.create_default_context()

    try:
        if smtp_use_ssl:
            with smtplib.SMTP_SSL(
                smtp_host,
                smtp_port,
                timeout=smtp_timeout,
                context=context
            ) as server:

                server.ehlo()
                server.login(smtp_username, smtp_password)
                server.send_message(
                    message,
                    from_addr=smtp_sender,
                    to_addrs=[email]
                )

        else:
            with smtplib.SMTP(
                smtp_host,
                smtp_port,
                timeout=smtp_timeout
            ) as server:

                server.ehlo()
                server.starttls(context=context)
                server.ehlo()

                server.login(smtp_username, smtp_password)

                server.send_message(
                    message,
                    from_addr=smtp_sender,
                    to_addrs=[email]
                )

        app.logger.info(
            'Registration OTP successfully sent to %s',
            email
        )

        return True

    except (smtplib.SMTPException, OSError):
        app.logger.exception(
            'Brevo SMTP email delivery failed for %s',
            email
        )
        raise

def send_password_reset_otp(app, email, otp):
    smtp_host = app.config.get('SMTP_HOST')
    smtp_port = int(app.config.get('SMTP_PORT', 587))
    smtp_username = app.config.get('SMTP_USERNAME')
    smtp_password = app.config.get('SMTP_PASSWORD')
    smtp_sender = app.config.get('SMTP_FROM') or smtp_username
    smtp_use_tls = app.config.get('SMTP_USE_TLS', True)
    smtp_use_ssl = app.config.get('SMTP_USE_SSL', False)
    smtp_timeout = int(app.config.get('SMTP_TIMEOUT', 30))

    if not all([smtp_host, smtp_username, smtp_password, smtp_sender]):
        raise RuntimeError('SMTP configuration is incomplete.')
    if smtp_use_tls and smtp_use_ssl:
        raise RuntimeError('SMTP TLS and SSL cannot both be enabled.')
    if smtp_use_tls and smtp_port != 587:
        raise RuntimeError('STARTTLS requires SMTP port 587.')
    if smtp_use_ssl and smtp_port != 465:
        raise RuntimeError('SMTP SSL requires port 465.')
    if not smtp_use_tls and not smtp_use_ssl:
        raise RuntimeError('Enable SMTP TLS or SSL for email delivery.')

    message = EmailMessage()
    message['Subject'] = 'Your Share & Reuse password reset code'
    message['From'] = smtp_sender
    message['To'] = email
    message.set_content(
        'We received a request to reset your Share & Reuse password.\n\n'
        f'Your 6-digit reset code is {otp}. It expires in 10 minutes.\n\n'
        'If you did not request this change, you can ignore this email.'
    )

    context = ssl.create_default_context()
    try:
        if smtp_use_ssl:
            with smtplib.SMTP_SSL(
                smtp_host,
                smtp_port,
                timeout=smtp_timeout,
                context=context
            ) as server:
                server.ehlo()
                server.login(smtp_username, smtp_password)
                server.send_message(
                    message,
                    from_addr=smtp_sender,
                    to_addrs=[email]
                )
        else:
            with smtplib.SMTP(
                smtp_host,
                smtp_port,
                timeout=smtp_timeout
            ) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(smtp_username, smtp_password)
                server.send_message(
                    message,
                    from_addr=smtp_sender,
                    to_addrs=[email]
                )
    except (OSError, smtplib.SMTPException) as exc:
        app.logger.exception('Password reset code delivery failed.')
        raise RuntimeError('Password reset code delivery failed.') from exc

    app.logger.info('Password reset code sent to %s', email)


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure upload directory exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    db.init_app(app)

    # Create database tables (including on Vercel cold starts)
    with app.app_context():
        db.create_all()
        provision_configured_admin(app)

    def is_configured_admin(user):
        admin_email = (app.config.get('ADMIN_EMAIL') or '').strip().lower()
        return bool(
            admin_email
            and user
            and user.role == 'admin'
            and user.is_active
            and user.email.strip().lower() == admin_email
        )

    # Auth helper decorators
    def login_required(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user_id = session.get('user_id')
            if not user_id:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('login', next=request.url))
            user = db.session.get(User, user_id)
            if not user or not user.is_active or (
                user.role == 'admin' and not is_configured_admin(user)
            ):
                session.clear()
                flash('Your session is no longer active. Please log in again.', 'warning')
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated_function
    def role_required(allowed_roles):
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                if 'user_id' not in session:
                    flash('Please login first.', 'warning')
                    return redirect(url_for('login'))

                user = User.query.get(session['user_id'])

                if not user or not user.is_active or user.role not in allowed_roles:
                    flash('Access denied.', 'danger')
                    return redirect(url_for('index'))

                return f(*args, **kwargs)

            return decorated_function
        return decorator
    @app.context_processor
    def inject_user():
        current_user = None
        current_org = None
        urgent_count = 0
        if 'user_id' in session:
            current_user = User.query.get(session['user_id'])
            if current_user and (
                not current_user.is_active
                or (current_user.role == 'admin' and not is_configured_admin(current_user))
            ):
                session.clear()
                current_user = None
            if current_user and current_user.role == 'organization':
                current_org = Organization.query.filter_by(user_id=current_user.id).first()
                # Count active urgent food listings
                now = datetime.utcnow()
                urgent_count = Donation.query.join(FoodDetail).filter(
                    Donation.category == 'food',
                    Donation.status == 'available',
                    FoodDetail.expiry_deadline <= now + timedelta(hours=4),
                    FoodDetail.expiry_deadline > now
                ).count()
        return dict(current_user=current_user, current_org=current_org, urgent_food_count=urgent_count)

    # Utility: Check allowed file extensions
    def allowed_file(filename):
        return '.' in filename and \
               filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

    def valid_image_file(file, filename):
        extension = filename.rsplit('.', 1)[1].lower()
        header = file.stream.read(12)
        file.stream.seek(0)
        if extension in {'jpg', 'jpeg'}:
            return header.startswith(b'\xff\xd8\xff')
        if extension == 'png':
            return header.startswith(b'\x89PNG\r\n\x1a\n')
        if extension == 'gif':
            return header.startswith((b'GIF87a', b'GIF89a'))
        if extension == 'webp':
            return header.startswith(b'RIFF') and header[8:12] == b'WEBP'
        return False

    def reset_serializer():
        return URLSafeTimedSerializer(app.config['SECRET_KEY'], salt='password-reset')

    def registration_otp_digest(email, otp):
        secret = app.config['SECRET_KEY'].encode('utf-8')
        return hmac.new(secret, f'{email}:{otp}'.encode('utf-8'), hashlib.sha256).hexdigest()

    def password_reset_otp_digest(email, otp):
        secret = app.config['SECRET_KEY'].encode('utf-8')
        value = f'password-reset:{email}:{otp}'.encode('utf-8')
        return hmac.new(secret, value, hashlib.sha256).hexdigest()

    def clear_password_reset_state():
        for key in (
            'password_reset_email',
            'password_reset_otp_hash',
            'password_reset_otp_expires_at',
            'password_reset_otp_attempts',
            'password_reset_otp_last_sent_at',
        ):
            session.pop(key, None)

    @app.route('/register/send-otp', methods=['POST'])
    
    def send_registration_code():
        data = request.get_json(silent=True) or {}
        email_value = data.get('email', '') if isinstance(data, dict) else ''

        if not isinstance(email_value, str):
            return jsonify(error='Enter a valid email address.'), 400

        email = email_value.strip().lower()

        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            return jsonify(error='Enter a valid email address.'), 400

        if User.query.filter(db.func.lower(User.email) == email).first():
            return jsonify(
                error='An account with this email already exists. Please log in.'
            ), 409

        now = int(time.time())
        last_sent_at = session.get('registration_otp_last_sent_at', 0)

        if now - last_sent_at < 60:
            return jsonify(
                error='Please wait a minute before requesting another code.'
            ), 429

        otp = f'{random.SystemRandom().randint(0, 999999):06d}'

        try:
            send_registration_otp(app, email, otp)

        except RuntimeError as exc:
            app.logger.exception('Brevo SMTP configuration error')
            return jsonify(
                error='Email OTP is not configured correctly. Check your Brevo SMTP settings.'
            ), 503

        except smtplib.SMTPAuthenticationError:
            app.logger.exception('Brevo SMTP authentication failed')
            return jsonify(
                error='Brevo rejected the SMTP login. Check your SMTP username and SMTP key.'
            ), 503

        except smtplib.SMTPRecipientsRefused:
            app.logger.exception('Brevo rejected the recipient email')
            return jsonify(
                error='The email provider rejected the recipient address. Please check the email address.'
            ), 503

        except (OSError, smtplib.SMTPException):
            app.logger.exception('Brevo OTP email delivery failed')
            return jsonify(
                error='Could not send the verification email. Please check your SMTP settings and try again.'
            ), 503

        session.pop('verified_registration_email', None)
        session.pop('registration_email_verified_until', None)

        session['registration_otp_email'] = email
        session['registration_otp_hash'] = registration_otp_digest(email, otp)
        session['registration_otp_expires_at'] = now + 600
        session['registration_otp_attempts'] = 0
        session['registration_otp_last_sent_at'] = now

        return jsonify(
            message='A verification code has been sent to your email.'
        )

    @app.route('/register/verify-otp', methods=['POST'])
    def verify_registration_code():
        data = request.get_json(silent=True) or {}
        email_value = data.get('email', '') if isinstance(data, dict) else ''
        otp_value = data.get('otp', '') if isinstance(data, dict) else ''
        if not isinstance(email_value, str) or not isinstance(otp_value, str):
            return jsonify(error='Enter the email address and 6-digit code.'), 400
        email = email_value.strip().lower()
        otp = otp_value.strip()
        if session.get('registration_otp_email') != email:
            return jsonify(error='Request a verification code for this email first.'), 400
        if int(time.time()) >= session.get('registration_otp_expires_at', 0):
            session.pop('registration_otp_hash', None)
            session.pop('registration_otp_email', None)
            session.pop('registration_otp_expires_at', None)
            session.pop('registration_otp_attempts', None)
            return jsonify(error='The code has expired. Request a new one.'), 400

        attempts = session.get('registration_otp_attempts', 0)
        if attempts >= 5:
            return jsonify(error='Too many incorrect attempts. Request a new code.'), 429
        session['registration_otp_attempts'] = attempts + 1
        expected_hash = session.get('registration_otp_hash', '')
        if not re.fullmatch(r'\d{6}', otp) or not hmac.compare_digest(
            expected_hash, registration_otp_digest(email, otp)
        ):
            return jsonify(error='That verification code is incorrect.'), 400

        session['verified_registration_email'] = email
        session['registration_email_verified_until'] = int(time.time()) + 1800
        session.pop('registration_otp_email', None)
        session.pop('registration_otp_hash', None)
        session.pop('registration_otp_expires_at', None)
        session.pop('registration_otp_attempts', None)
        return jsonify(message='Email verified. You can complete registration.')

    @app.route('/forgot-password', methods=['GET', 'POST'])
    def forgot_password():
        if request.method == 'POST':
            email = request.form.get('email', '').strip().lower()
            now = int(time.time())
            if (
                session.get('password_reset_email') == email
                and now - session.get('password_reset_otp_last_sent_at', 0) < 60
            ):
                flash(
                    'If an account exists for that email, a reset code was sent '
                    'or was recently sent. Check your inbox and spam folder.',
                    'info'
                )
                return redirect(url_for('forgot_password'))

            clear_password_reset_state()
            user = User.query.filter(db.func.lower(User.email) == email).first()
            if user:
                otp = f'{secrets.randbelow(1_000_000):06d}'
                try:
                    send_password_reset_otp(app, user.email, otp)
                except RuntimeError as exc:
                    app.logger.warning(
                        'Could not send a password reset code: %s',
                        exc
                    )
                    flash(
                        'We could not send a password reset code right now. '
                        'Please try again later.',
                        'danger'
                    )
                else:
                    session['password_reset_email'] = user.email
                    session['password_reset_otp_hash'] = password_reset_otp_digest(
                        user.email,
                        otp
                    )
                    session['password_reset_otp_expires_at'] = now + 600
                    session['password_reset_otp_attempts'] = 0
                    session['password_reset_otp_last_sent_at'] = now
                    flash(
                        'If an account exists for that email, a reset code has been sent. '
                        'Check your inbox and spam folder. The code expires in 10 minutes.',
                        'info'
                    )
            else:
                flash(
                    'If an account exists for that email, a reset code has been sent. '
                    'Check your inbox and spam folder. The code expires in 10 minutes.',
                    'info'
                )
            return redirect(url_for('forgot_password'))
        return render_template('forgot_password.html')

    @app.route('/reset-password', methods=['GET', 'POST'])
    def reset_password():
        email = session.get('password_reset_email')
        expected_hash = session.get('password_reset_otp_hash', '')
        if not email or not expected_hash:
            flash('Request a password reset code first.', 'warning')
            return redirect(url_for('forgot_password'))

        if int(time.time()) >= session.get('password_reset_otp_expires_at', 0):
            clear_password_reset_state()
            flash('That reset code has expired. Request a new one.', 'warning')
            return redirect(url_for('forgot_password'))

        if request.method == 'POST':
            password = request.form.get('password', '')
            confirm = request.form.get('confirm_password', '')
            if len(password) < 8:
                flash('Choose a password with at least 8 characters.', 'danger')
                return redirect(url_for('forgot_password'))
            if password != confirm:
                flash('Passwords do not match.', 'danger')
                return redirect(url_for('forgot_password'))

            attempts = session.get('password_reset_otp_attempts', 0)
            if attempts >= 5:
                clear_password_reset_state()
                flash('Too many incorrect codes. Request a new reset code.', 'danger')
                return redirect(url_for('forgot_password'))

            otp = request.form.get('otp', '').strip()
            session['password_reset_otp_attempts'] = attempts + 1
            if not re.fullmatch(r'\d{6}', otp) or not hmac.compare_digest(
                expected_hash,
                password_reset_otp_digest(email, otp)
            ):
                flash('That reset code is incorrect.', 'danger')
                return redirect(url_for('forgot_password'))

            user = User.query.filter(db.func.lower(User.email) == email.lower()).first()
            if not user:
                clear_password_reset_state()
                flash('Account not found. Request a new reset code.', 'warning')
                return redirect(url_for('forgot_password'))

            user.set_password(password)
            db.session.commit()
            clear_password_reset_state()
            flash('Password updated. You can now sign in.', 'success')
            return redirect(url_for('login'))

        return render_template('reset_password.html', otp_required=True)

    @app.route('/reset-password/<token>', methods=['GET', 'POST'])
    def reset_password_link(token):
        try:
            email = reset_serializer().loads(token, max_age=1800)
        except SignatureExpired:
            flash('That reset link has expired. Request a new one.', 'warning')
            return redirect(url_for('forgot_password'))
        except BadSignature:
            flash('That reset link is invalid. Request a new one.', 'danger')
            return redirect(url_for('forgot_password'))
        user = User.query.filter_by(email=email).first()
        if not user:
            flash('Account not found. Request a new reset link.', 'warning')
            return redirect(url_for('forgot_password'))
        if request.method == 'POST':
            password = request.form.get('password', '')
            confirm = request.form.get('confirm_password', '')
            if len(password) < 8:
                flash('Choose a password with at least 8 characters.', 'danger')
            elif password != confirm:
                flash('Passwords do not match.', 'danger')
            else:
                user.set_password(password)
                db.session.commit()
                flash('Password updated. You can now sign in.', 'success')
                return redirect(url_for('login'))
        return render_template('reset_password.html', otp_required=False)

    @app.route('/api/classify-food', methods=['POST'])
    @login_required
    @role_required(['donor'])
    def classify_food_image():
        image = request.files.get('image')
        if not image or not image.filename or not allowed_file(image.filename):
            return jsonify(error='Choose a supported image first.'), 400
        endpoint = app.config.get('FOOD_CLASSIFIER_URL')
        if not endpoint:
            return jsonify(error='AI image checking is not configured. Set FOOD_CLASSIFIER_URL and FOOD_CLASSIFIER_TOKEN.'), 503
        payload = image.read()
        if len(payload) > 8 * 1024 * 1024:
            return jsonify(error='Image must be 8 MB or smaller.'), 413
        headers = {'Content-Type': image.mimetype or 'application/octet-stream'}
        token = app.config.get('FOOD_CLASSIFIER_TOKEN')
        if token:
            headers['Authorization'] = 'Bearer ' + token
        try:
            req = urllib.request.Request(endpoint, data=payload, headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=20) as response:
                result = json.loads(response.read().decode('utf-8'))
            # Hugging Face image-classification response: [{label, score}, ...]
            predictions = result if isinstance(result, list) else result.get('predictions', [])
            food_terms = ('food', 'dish', 'meal', 'fruit', 'vegetable', 'bread', 'meat', 'produce', 'grocery', 'pizza', 'salad')
            best = max(predictions, key=lambda item: float(item.get('score', 0)), default={})
            label = str(best.get('label', 'unknown'))
            is_food = any(term in label.lower() for term in food_terms)
            return jsonify(is_food=is_food, label=label, confidence=round(float(best.get('score', 0)), 3))
        except (urllib.error.URLError, TimeoutError, ValueError, TypeError) as exc:
            app.logger.warning('Food classification failed: %s', exc)
            return jsonify(error='AI image check failed. Try again or continue with a manual review.'), 502

    # ==========================================
    # PUBLIC ROUTES
    # ==========================================

    @app.route('/uploads/<path:filename>')
    def uploaded_image(filename):
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

    @app.route('/')
    def index():
        # Impact counters
        total_donations = Donation.query.count()
        completed_donations = Donation.query.filter_by(status='completed').count()
        total_food_kg = db.session.query(db.func.sum(Donation.quantity)).filter(
            Donation.category == 'food', Donation.status == 'completed'
        ).scalar() or 0.0
        total_clothes_pcs = db.session.query(db.func.sum(Donation.quantity)).filter(
            Donation.category == 'clothes', Donation.status == 'completed'
        ).scalar() or 0.0
        verified_orgs_count = Organization.query.filter_by(is_verified=True).count()

        # Recent active donations
        recent_donations = Donation.query.filter_by(status='available').order_by(
            Donation.created_at.desc()
        ).limit(6).all()
        donor_of_month = get_donor_of_month()
        now = datetime.utcnow()

        return render_template(
            'index.html',
            total_donations=total_donations,
            completed_donations=completed_donations,
            total_food_kg=round(total_food_kg, 1),
            total_clothes_pcs=int(total_clothes_pcs),
            verified_orgs_count=verified_orgs_count,
            recent_donations=recent_donations,
            donor_of_month=donor_of_month,
            donor_month_name=now.strftime('%B %Y')
        )

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if 'user_id' in session:
            user = User.query.get(session['user_id'])
            if user and user.role == 'admin' and not is_configured_admin(user):
                session.clear()
                flash('This administrator account is not authorized.', 'danger')
            elif user:
                if user.role == 'donor':
                    return redirect(url_for('donor_dashboard'))
                elif user.role == 'organization':
                    return redirect(url_for('org_dashboard'))
                elif user.role == 'admin':
                    return redirect(url_for('admin_dashboard'))

        if request.method == 'POST':
            email = request.form.get('email', '').strip().lower()
            password = request.form.get('password', '')

            user = User.query.filter(db.func.lower(User.email) == email).first()
            if (
                user
                and user.check_password(password)
                and (user.role != 'admin' or is_configured_admin(user))
            ):
                if not user.is_active:
                    flash('Your account has been deactivated. Please contact support.', 'danger')
                    return redirect(url_for('login'))

                session.clear()
                session['user_id'] = user.id
                session['user_role'] = user.role
                session['user_name'] = user.full_name
                flash(f'Welcome back, {user.full_name}!', 'success')

                # Redirect based on role
                next_page = request.args.get('next')
                if next_page:
                    requested_url = urlsplit(urljoin(request.host_url, next_page))
                    local_url = urlsplit(request.host_url)
                    if (
                        requested_url.scheme in {'http', 'https'}
                        and requested_url.netloc == local_url.netloc
                        and not next_page.startswith('//')
                        and '\\' not in next_page
                    ):
                        return redirect(requested_url.geturl())
                if user.role == 'donor':
                    return redirect(url_for('donor_dashboard'))
                elif user.role == 'organization':
                    return redirect(url_for('org_dashboard'))
                elif user.role == 'admin':
                    return redirect(url_for('admin_dashboard'))
            else:
                flash('Invalid email or password. Please try again.', 'danger')

        return render_template('login.html')

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            role = request.form.get('role', 'donor')
            if role not in {'donor', 'organization'}:
                flash(
                    'Only donor and organization accounts can register.',
                    'danger'
                )
                return redirect(url_for('register'))

            email = (request.form.get('email') or '').strip().lower()
            password = request.form.get('password') or ''
            full_name = (request.form.get('full_name') or '').strip()
            phone = (request.form.get('phone') or '').strip()
            address = (request.form.get('address') or '').strip()
            city = (request.form.get('city') or 'Bagalkote').strip()
            if (
                not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email)
                or not full_name
                or len(full_name) > 120
                or len(phone) < 7
                or len(phone) > 20
                or not address
                or not city
                or len(password) < 8
            ):
                flash('Enter valid account details and choose a password with at least 8 characters.', 'danger')
                return redirect(url_for('register'))

            try:
                lat = float(request.form.get('latitude', 16.1853))
                lon = float(request.form.get('longitude', 75.6968))
            except (TypeError, ValueError):
                flash('Enter valid latitude and longitude values.', 'danger')
                return redirect(url_for('register'))
            if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                flash('Latitude must be between -90 and 90 and longitude between -180 and 180.', 'danger')
                return redirect(url_for('register'))

            if User.query.filter(db.func.lower(User.email) == email).first():
                flash('An account with this email already exists. Please log in.', 'warning')
                return redirect(url_for('register'))

            if (
                session.get('verified_registration_email') != email
                or int(time.time()) >= session.get('registration_email_verified_until', 0)
            ):
                flash('Please verify your email address with the OTP before registering.', 'warning')
                return redirect(url_for('register'))

            user = User(
                email=email,
                full_name=full_name,
                phone=phone,
                role=role,
                address=address,
                city=city,
                latitude=lat,
                longitude=lon,
                is_active=True
            )
            user.set_password(password)

            if role == 'donor':
                donor_type = request.form.get('donor_type', 'person')
                if donor_type not in {'hotel', 'function_hall', 'college', 'person', 'company'}:
                    flash('Choose a valid donor category.', 'danger')
                    return redirect(url_for('register'))
                user.donor_type = donor_type
                db.session.add(user)
                db.session.commit()
                session.pop('verified_registration_email', None)
                session.pop('registration_email_verified_until', None)
                flash('Donor registration successful! Please log in.', 'success')
                return redirect(url_for('login'))

            elif role == 'organization':
                db.session.add(user)
                db.session.flush()

                org_name = (request.form.get('org_name') or full_name).strip()
                org_type = request.form.get('org_type', 'ngo')
                registration_no = (request.form.get('registration_no') or '').strip()
                description = (request.form.get('description') or '').strip()
                accepts_food = 'accepts_food' in request.form
                accepts_clothes = 'accepts_clothes' in request.form
                accepts_damaged_clothes = 'accepts_damaged_clothes' in request.form
                capacity_note = (request.form.get('capacity_note') or '').strip()
                if not org_name or org_type not in {'orphanage', 'old_age_home', 'food_bank', 'recycler', 'ngo'}:
                    db.session.rollback()
                    flash('Enter a valid organization name and classification.', 'danger')
                    return redirect(url_for('register'))

                org = Organization(
                    user_id=user.id,
                    org_name=org_name,
                    org_type=org_type,
                    registration_no=registration_no,
                    description=description,
                    accepts_food=accepts_food,
                    accepts_clothes=accepts_clothes,
                    accepts_damaged_clothes=accepts_damaged_clothes,
                    capacity_note=capacity_note,
                    is_verified=False  # Requires admin review
                )
                db.session.add(org)
                db.session.commit()
                session.pop('verified_registration_email', None)
                session.pop('registration_email_verified_until', None)
                flash('Organization registered successfully! It will be reviewed by Admin shortly.', 'info')
                return redirect(url_for('login'))

        return render_template('register.html')

    @app.route('/logout')
    def logout():
        session.clear()
        flash('You have been logged out successfully.', 'info')
        return redirect(url_for('index'))

    # ==========================================
    # DONOR ROUTES
    # ==========================================

    @app.route('/donor/dashboard')
    @login_required
    @role_required(['donor'])
    def donor_dashboard():
        user = User.query.get(session['user_id'])
        donations = Donation.query.filter_by(donor_id=user.id).order_by(
            Donation.created_at.desc()
        ).all()

        total_food_kg = sum(d.quantity for d in donations if d.category == 'food' and d.status == 'completed')
        total_clothes_pcs = sum(d.quantity for d in donations if d.category == 'clothes' and d.status == 'completed')
        active_count = sum(1 for d in donations if d.status in ['available', 'requested', 'accepted', 'in_transit'])
        completed_count = sum(1 for d in donations if d.status == 'completed')
        monthly_winner = get_donor_of_month()
        is_donor_of_month = bool(
            monthly_winner and monthly_winner[0].id == user.id
        )

        return render_template(
            'donor_dashboard.html',
            donations=donations,
            total_food_kg=round(total_food_kg, 1),
            total_clothes_pcs=int(total_clothes_pcs),
            active_count=active_count,
            completed_count=completed_count,
            is_donor_of_month=is_donor_of_month,
            donor_month_name=datetime.utcnow().strftime('%B %Y')
        )

    @app.route('/donor/create-donation', methods=['GET', 'POST'])
    @login_required
    @role_required(['donor'])
    def create_donation():
        user = User.query.get(session['user_id'])

        if request.method == 'POST':
            category = request.form.get('category', 'food')
            title = (request.form.get('title') or '').strip()
            description = (request.form.get('description') or '').strip()
            if category not in {'food', 'clothes'}:
                flash('Choose food or clothes as the donation category.', 'danger')
                return redirect(url_for('create_donation'))
            if not title or len(title) > 150 or not description:
                flash('Enter a donation title and description (title must be 150 characters or fewer).', 'danger')
                return redirect(url_for('create_donation'))
            try:
                quantity = float(request.form.get('quantity', 1.0))
            except (TypeError, ValueError):
                quantity = 0
            if not math.isfinite(quantity) or quantity <= 0:
                flash('Enter a valid quantity greater than zero.', 'danger')
                return redirect(url_for('create_donation'))
            quantity_unit = infer_quantity_unit(title, category)
            pickup_address = (request.form.get('pickup_address') or user.address or '').strip()
            city = (request.form.get('city') or user.city or '').strip()
            if not pickup_address or not city:
                flash('Enter a pickup address and city.', 'danger')
                return redirect(url_for('create_donation'))

            try:
                lat = float(request.form.get('latitude', user.latitude or 16.1853))
                lon = float(request.form.get('longitude', user.longitude or 75.6968))
            except (TypeError, ValueError):
                flash('Enter valid pickup coordinates.', 'danger')
                return redirect(url_for('create_donation'))
            if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                flash('Pickup coordinates are outside the valid latitude or longitude range.', 'danger')
                return redirect(url_for('create_donation'))

            food_type = None
            storage_condition = None
            allergen_info = ''
            prep_time = None
            expiry_deadline = None
            clothes_type = None
            condition = None
            target_age_group = None
            clean_washed = False
            if category == 'food':
                food_type = request.form.get('food_type', 'cooked')
                storage_condition = request.form.get('storage_condition', 'ambient')
                if food_type not in {'cooked', 'packaged', 'bakery', 'raw_produce'}:
                    flash('Choose a valid food type.', 'danger')
                    return redirect(url_for('create_donation'))
                if storage_condition not in {'hot', 'ambient', 'refrigerated', 'frozen'}:
                    flash('Choose a valid storage condition.', 'danger')
                    return redirect(url_for('create_donation'))
                allergen_info = request.form.get('allergen_info', '').strip()
                try:
                    prep_str = request.form.get('preparation_time', '').strip()
                    expiry_str = request.form.get('expiry_deadline', '').strip()
                    now = datetime.utcnow()
                    prep_time = datetime.fromisoformat(prep_str) if prep_str else now
                    if expiry_str:
                        expiry_deadline = datetime.fromisoformat(expiry_str)
                    else:
                        default_hours = 4 if food_type == 'cooked' else 24
                        expiry_deadline = now + timedelta(hours=default_hours)
                except ValueError:
                    flash('Enter valid food preparation and pickup deadline times.', 'danger')
                    return redirect(url_for('create_donation'))
                if expiry_deadline <= now or prep_time > now or prep_time > expiry_deadline:
                    flash('Food preparation must be in the past and its pickup deadline must be in the future.', 'danger')
                    return redirect(url_for('create_donation'))
            else:
                clothes_type = request.form.get('clothes_type', 'mixed')
                condition = request.form.get('condition', 'reusable')
                target_age_group = request.form.get('target_age_group', 'all')
                if clothes_type not in {'mixed', 'kids', 'winterwear', 'men', 'women'}:
                    flash('Choose a valid clothing classification.', 'danger')
                    return redirect(url_for('create_donation'))
                if condition not in {'reusable', 'damaged_recycling'}:
                    flash('Choose a valid clothing condition.', 'danger')
                    return redirect(url_for('create_donation'))
                if target_age_group not in {'all', 'children', 'adults', 'elderly'}:
                    flash('Choose a valid target demographic.', 'danger')
                    return redirect(url_for('create_donation'))
                clean_washed = 'clean_washed' in request.form

            # Handle image upload
            image_url = None
            file = request.files.get('image')
            has_image = bool(file and file.filename)
            if category == 'food' and not has_image:
                flash('A photo is required for food donations.', 'danger')
                return redirect(url_for('create_donation'))
            if has_image and (
                not allowed_file(file.filename)
                or not valid_image_file(file, file.filename)
            ):
                flash('Image is not uploaded. Choose a valid image file.', 'danger')
                return redirect(url_for('create_donation'))
            if has_image:
                safe_name = secure_filename(file.filename)
                filename = secure_filename(
                    f"don_{int(datetime.utcnow().timestamp())}_{secrets.token_hex(4)}_{safe_name}"
                )
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(file_path)
                image_url = url_for('uploaded_image', filename=filename)

            # Default fallback images if none uploaded
            if not image_url:
                if category == 'food':
                    image_url = 'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=600&auto=format&fit=crop&q=80'
                else:
                    image_url = 'https://images.unsplash.com/photo-1489987707025-afc232f7ea0f?w=600&auto=format&fit=crop&q=80'

            # 4-digit pickup OTP verification pin
            verification_pin = str(random.randint(1000, 9999))

            donation = Donation(
                donor_id=user.id,
                title=title,
                category=category,
                description=description,
                quantity=quantity,
                quantity_unit=quantity_unit,
                status='available',
                pickup_address=pickup_address,
                city=city,
                latitude=lat,
                longitude=lon,
                image_url=image_url,
                verification_pin=verification_pin
            )
            db.session.add(donation)
            db.session.flush()

            # Process Food Specifics
            if category == 'food':
                # Flag as urgent if deadline is within 4 hours
                hours_left = (expiry_deadline - datetime.utcnow()).total_seconds() / 3600.0
                is_urgent = hours_left <= 4.0

                food_detail = FoodDetail(
                    donation_id=donation.id,
                    food_type=food_type,
                    preparation_time=prep_time,
                    expiry_deadline=expiry_deadline,
                    storage_condition=storage_condition,
                    allergen_info=allergen_info,
                    is_urgent=is_urgent
                )
                db.session.add(food_detail)

            # Process Clothes Specifics
            elif category == 'clothes':
                clothes_detail = ClothesDetail(
                    donation_id=donation.id,
                    clothes_type=clothes_type,
                    condition=condition,
                    target_age_group=target_age_group,
                    clean_washed=clean_washed
                )
                db.session.add(clothes_detail)

            db.session.commit()
            flash('Donation created successfully! Finding nearby matching organizations...', 'success')
            return redirect(url_for('nearby_orgs', donation_id=donation.id))

        # Default expiry suggestion (4 hours from now)
        suggested_expiry = (datetime.utcnow() + timedelta(hours=4)).strftime('%Y-%m-%dT%H:%M')
        suggested_prep = datetime.utcnow().strftime('%Y-%m-%dT%H:%M')

        return render_template(
            'create_donation.html',
            user=user,
            suggested_expiry=suggested_expiry,
            suggested_prep=suggested_prep
        )

    @app.route('/donor/donation/<int:donation_id>/nearby')
    @login_required
    def nearby_orgs(donation_id):
        donation = Donation.query.get_or_404(donation_id)
        matches = find_matching_organizations(donation)
        requests_by_org = {
            item.organization_id: item
            for item in DonationRequest.query.filter_by(donation_id=donation.id).all()
        }
        return render_template(
            'nearby_orgs.html', donation=donation, matches=matches,
            requests_by_org=requests_by_org
        )

    @app.route('/donor/donation/<int:donation_id>/request-org/<int:org_id>', methods=['POST'])
    @login_required
    @role_required(['donor'])
    def request_organization(donation_id, org_id):
        donation = Donation.query.get_or_404(donation_id)
        org = Organization.query.get_or_404(org_id)

        if donation.donor_id != session['user_id']:
            flash('You can only send requests for your own donations.', 'danger')
            return redirect(url_for('donor_dashboard'))
        if donation.status not in ['available', 'requested']:
            flash('This donation has already been accepted and is unavailable.', 'warning')
            return redirect(url_for('donation_detail', donation_id=donation.id))
        if not org.is_verified:
            flash('Pickup requests can only be sent to verified organizations.', 'warning')
            return redirect(url_for('nearby_orgs', donation_id=donation.id))

        pickup_request = DonationRequest.query.filter_by(
            donation_id=donation.id, organization_id=org.id
        ).first()
        if pickup_request:
            flash(f'A request to {org.org_name} has already been sent.', 'info')
            return redirect(url_for('nearby_orgs', donation_id=donation.id))

        db.session.add(DonationRequest(donation_id=donation.id, organization_id=org.id))
        donation.status = 'requested'
        db.session.commit()
        flash(f'Pickup request sent to {org.org_name}. You can send it to other matching organizations too.', 'success')
        return redirect(url_for('nearby_orgs', donation_id=donation.id))

    @app.route('/donor/donation/<int:donation_id>/request-orgs', methods=['POST'])
    @login_required
    @role_required(['donor'])
    def request_organizations(donation_id):
        donation = Donation.query.get_or_404(donation_id)
        if donation.donor_id != session['user_id']:
            flash('You can only send requests for your own donations.', 'danger')
            return redirect(url_for('donor_dashboard'))
        if donation.status not in ['available', 'requested']:
            flash('This donation has already been accepted and is unavailable.', 'warning')
            return redirect(url_for('nearby_orgs', donation_id=donation.id))

        try:
            selected_ids = {int(value) for value in request.form.getlist('organization_ids')}
        except (TypeError, ValueError):
            selected_ids = set()
        if not selected_ids:
            flash('Select at least one organization before sending requests.', 'warning')
            return redirect(url_for('nearby_orgs', donation_id=donation.id))

        matching_ids = {
            match['organization'].id
            for match in find_matching_organizations(donation)
        }
        selected_ids &= matching_ids
        organizations = Organization.query.filter(
            Organization.id.in_(selected_ids), Organization.is_verified.is_(True)
        ).all() if selected_ids else []

        sent_count = 0
        for org in organizations:
            existing = DonationRequest.query.filter_by(
                donation_id=donation.id, organization_id=org.id
            ).first()
            if existing:
                continue
            db.session.add(DonationRequest(donation_id=donation.id, organization_id=org.id))
            sent_count += 1

        if sent_count:
            donation.status = 'requested'
            db.session.commit()
            flash(f'Pickup requests sent to {sent_count} organization(s). The first to accept will receive the donation.', 'success')
        else:
            db.session.rollback()
            flash('No new requests were sent. The selected organizations may already have a request or may no longer be eligible.', 'info')
        return redirect(url_for('nearby_orgs', donation_id=donation.id))

    @app.route('/organization/donation/<int:donation_id>/accept', methods=['POST'])
    @login_required
    @role_required(['organization'])
    def accept_donation(donation_id):
        user = User.query.get(session['user_id'])
        org = Organization.query.filter_by(user_id=user.id).first_or_404()
        donation = Donation.query.get_or_404(donation_id)
        pickup_request = DonationRequest.query.filter_by(
            donation_id=donation.id, organization_id=org.id, status='pending'
        ).first()

        if not org.is_verified:
            flash('Your organization must be verified before accepting donations.', 'warning')
            return redirect(url_for('org_dashboard'))
        if donation.status == 'requested' and not pickup_request:
            flash('This pickup request was sent to another organization.', 'warning')
            return redirect(url_for('org_dashboard'))
        if donation.status not in ['available', 'requested']:
            flash('Another organization has already accepted this donation.', 'warning')
            return redirect(url_for('org_dashboard'))

        # The conditional update makes the first successful acceptance the winner.
        claimed = Donation.query.filter(
            Donation.id == donation.id,
            Donation.status.in_(['available', 'requested'])
        ).update({Donation.status: 'accepted'}, synchronize_session=False)
        if claimed != 1:
            db.session.rollback()
            flash('Another organization accepted this donation first. It is now unavailable.', 'warning')
            return redirect(url_for('org_dashboard'))

        if not pickup_request:
            pickup_request = DonationRequest(
                donation_id=donation.id, organization_id=org.id, status='pending'
            )
            db.session.add(pickup_request)
            db.session.flush()
        pickup_request.status = 'accepted'
        DonationRequest.query.filter(
            DonationRequest.donation_id == donation.id,
            DonationRequest.organization_id != org.id,
            DonationRequest.status == 'pending'
        ).update({DonationRequest.status: 'unavailable'}, synchronize_session=False)

        assignment = DonationAssignment.query.filter_by(donation_id=donation.id).first()
        if not assignment:
            assignment = DonationAssignment(donation_id=donation.id, organization_id=org.id)
            db.session.add(assignment)
        assignment.organization_id = org.id
        assignment.status = 'accepted'
        assignment.volunteer_name = request.form.get('volunteer_name', '').strip()
        assignment.volunteer_phone = request.form.get('volunteer_phone', '').strip()
        assignment.notes = request.form.get('notes', '').strip()
        pickup_time = request.form.get('pickup_time', '').strip()
        if pickup_time:
            try:
                assignment.scheduled_pickup_time = datetime.strptime(pickup_time, '%Y-%m-%dT%H:%M')
            except ValueError:
                db.session.rollback()
                flash('Enter a valid pickup time.', 'danger')
                return redirect(url_for('org_dashboard'))

        db.session.commit()
        flash('Donation accepted. It is now unavailable to all other organizations.', 'success')
        return redirect('/organization/active-pickups')

    @app.route('/donor/donation/<int:donation_id>/cancel', methods=['POST'])
    @login_required
    def cancel_donation(donation_id):
        donation = Donation.query.get_or_404(donation_id)
        user = User.query.get(session['user_id'])
        if not user or (
            donation.donor_id != user.id and not is_configured_admin(user)
        ):
            flash('Unauthorized action.', 'danger')
            return redirect(url_for('donor_dashboard'))

        is_admin = is_configured_admin(user)
        if donation.status in {'completed', 'cancelled'} or (
            not is_admin and donation.status not in {'available', 'requested'}
        ):
            flash('This donation can no longer be cancelled from the donor dashboard.', 'warning')
            return redirect(url_for('donor_dashboard'))

        donation.status = 'cancelled'
        DonationRequest.query.filter_by(
            donation_id=donation.id,
            status='pending'
        ).update({DonationRequest.status: 'unavailable'}, synchronize_session=False)
        if is_admin and donation.assignment:
            donation.assignment.status = 'cancelled'
        db.session.commit()
        flash('Donation has been cancelled.', 'info')
        return redirect(url_for('donor_dashboard'))

    # ==========================================
    # ORGANIZATION ROUTES
    # ==========================================


    @app.route('/organization/dashboard')
    @login_required
    @role_required(['organization'])
    def org_dashboard():
        user = User.query.get(session['user_id'])
        org = Organization.query.filter_by(user_id=user.id).first_or_404()

        unavailable_requests = DonationRequest.query.filter_by(
            organization_id=org.id,
            status='unavailable'
        ).order_by(DonationRequest.id.desc()).limit(5).all()

        category_filter = request.args.get('category', 'all')
        urgency_filter = request.args.get('urgent', 'all')

        # Get available donations and requests assigned to this organization
        query = Donation.query.filter(
            (Donation.status == 'available') |
            (
                (Donation.status == 'requested') &
                Donation.requests.any(and_(
                    DonationRequest.organization_id == org.id,
                    DonationRequest.status == 'pending'
                ))
            )
        )

        if category_filter == 'food':
            query = query.filter(Donation.category == 'food')
        elif category_filter == 'clothes':
            query = query.filter(Donation.category == 'clothes')

        available_donations = query.order_by(
            Donation.created_at.desc()
        ).all()

        donation_cards = []
        now = datetime.utcnow()

        for don in available_donations:

            # 1. Remove already accepted or completed pickups
            assignment = don.assignment

            if assignment and assignment.status in [
                'accepted',
                'in_transit',
                'completed',
                'cancelled'
            ]:
                continue

            # 2. Remove expired food donations
            if don.category == 'food' and don.food_detail:
                expiry = don.food_detail.expiry_deadline

                if expiry and expiry <= now:
                    continue

            # 3. Check organization capabilities
            if don.category == 'food' and not org.accepts_food:
                continue

            if don.category == 'clothes':
                if don.clothes_detail and don.clothes_detail.condition == 'damaged_recycling':
                    if not (
                        org.accepts_damaged_clothes or
                        org.org_type == 'recycler'
                    ):
                        continue
                elif not org.accepts_clothes:
                    continue

            # 4. Calculate distance and travel time
            dist = haversine_distance(
                user.latitude,
                user.longitude,
                don.latitude,
                don.longitude
            )

            transit_mins = estimate_transit_time_minutes(dist)

            # 5. Calculate urgency
            is_urgent = False
            hours_left = None

            if don.category == 'food' and don.food_detail:
                expiry = don.food_detail.expiry_deadline

                if expiry:
                    diff = (expiry - now).total_seconds() / 3600.0
                    hours_left = round(diff, 1)

                    if hours_left <= 4.0:
                        is_urgent = True

            if urgency_filter == 'yes' and not is_urgent:
                continue

            # 6. Add valid donations only
            donation_cards.append({
                'donation': don,
                'distance_km': dist,
                'transit_mins': transit_mins,
                'is_urgent': is_urgent,
                'hours_left': hours_left
            })

        # Urgent food first, then shortest distance
        donation_cards.sort(
            key=lambda x: (
                not x['is_urgent'],
                x['distance_km']
            )
        )

        # Active pickups
        active_pickups_count = DonationAssignment.query.filter(
            DonationAssignment.organization_id == org.id,
            DonationAssignment.status.in_(['accepted', 'in_transit'])
        ).count()

        # Completed pickups
        completed_pickups_count = DonationAssignment.query.filter(
            DonationAssignment.organization_id == org.id,
            DonationAssignment.status == 'completed'
        ).count()

        return render_template(
            'org_dashboard.html',
            org=org,
            donation_cards=donation_cards,
            unavailable_requests=unavailable_requests,
            active_pickups_count=active_pickups_count,
            completed_pickups_count=completed_pickups_count,
            category_filter=category_filter,
            urgency_filter=urgency_filter
        )

    @app.route('/organization/pickups')
    @app.route('/organization/active-pickups')
    @login_required
    @role_required(['organization'])
    def accepted_pickups():
        org = Organization.query.filter_by(
            user_id=session['user_id']
        ).first_or_404()
        assignments = DonationAssignment.query.filter(
            DonationAssignment.organization_id == org.id,
            DonationAssignment.status.in_(['accepted', 'in_transit'])
        ).order_by(
            DonationAssignment.id.desc()
        ).all()
        return render_template(
            'accepted_pickups.html',
            assignments=assignments,
            org=org
        )

    @app.route(
        '/organization/update-pickup-status/<int:assignment_id>',
        methods=['POST']
    )
    @login_required
    @role_required(['organization'])
    def update_pickup_status(assignment_id):
        org = Organization.query.filter_by(
            user_id=session['user_id']
        ).first_or_404()
        assignment = DonationAssignment.query.filter_by(
            id=assignment_id,
            organization_id=org.id
        ).first_or_404()
        new_status = request.form.get('status')

        if new_status == 'in_transit' and assignment.status == 'accepted':
            assignment.status = 'in_transit'
            assignment.donation.status = 'in_transit'
            db.session.commit()
            flash('Status updated: Volunteer is out for pickup!', 'info')
        elif new_status == 'completed' and assignment.status == 'in_transit':
            pin_entered = request.form.get('verification_pin', '').strip()
            if pin_entered != assignment.donation.verification_pin:
                flash(
                    'Incorrect Verification PIN! Please ask the donor for their 4-digit pickup PIN.',
                    'danger'
                )
            else:
                completed_at = datetime.utcnow()
                assignment.status = 'completed'
                assignment.actual_pickup_time = completed_at
                assignment.donation.status = 'completed'
                assignment.donation.completed_at = completed_at
                db.session.commit()
                flash(
                    'Donation verified and marked completed! Thank you for reducing waste.',
                    'success'
                )
        else:
            flash('That pickup status change is not allowed.', 'warning')

        return redirect('/organization/active-pickups')

    # ==========================================
    # DETAILS, HISTORY & CERTIFICATE
    # ==========================================

    @app.route('/donation/<int:donation_id>')
    def donation_detail(donation_id):
        donation = Donation.query.get_or_404(donation_id)
        viewer = db.session.get(User, session.get('user_id')) if session.get('user_id') else None
        assigned_org = donation.assignment.organization if donation.assignment else None
        can_view_pickup_location = bool(
            viewer
            and (
                viewer.id == donation.donor_id
                or is_configured_admin(viewer)
                or (assigned_org and assigned_org.user_id == viewer.id)
            )
        )
        matches = find_matching_organizations(
            donation
        ) if donation.status == 'available' else []

        return render_template(
            'donation_detail.html',
            donation=donation,
            matches=matches,
            can_view_pickup_location=can_view_pickup_location
        )

    @app.route('/history')
    @login_required
    def donation_history():
        user = User.query.get(session['user_id'])

        if user.role == 'donor':
            donations = Donation.query.filter_by(
                donor_id=user.id
            ).order_by(Donation.created_at.desc()).all()

        elif user.role == 'organization':
            org = Organization.query.filter_by(
                user_id=user.id
            ).first()

            if org:
                donations = [a.donation for a in org.assignments]
            else:
                donations = []

        else:
            donations = Donation.query.order_by(
                Donation.created_at.desc()
            ).all()

        return render_template(
            'donation_history.html',
            donations=donations
        )

    @app.route('/certificate/<int:donation_id>')
    @login_required
    def certificate(donation_id):
        donation = Donation.query.get_or_404(donation_id)
        user = db.session.get(User, session['user_id'])
        assigned_org = donation.assignment.organization if donation.assignment else None
        is_authorized = bool(
            user
            and (
                user.id == donation.donor_id
                or is_configured_admin(user)
                or (assigned_org and assigned_org.user_id == user.id)
            )
        )
        if not is_authorized:
            flash('This certificate is only available to the donor and assigned organization.', 'danger')
            return redirect(url_for('donation_history'))

        if donation.status != 'completed':
            flash(
                'Certificate is only available for completed donations.',
                'info'
            )
            return redirect(
                url_for('donation_detail', donation_id=donation.id)
            )

        return render_template(
            'certificate.html',
            donation=donation
        )

    # ==========================================
    # ADMIN AUTHORIZATION
    # ==========================================

    def admin_required(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):

            if 'user_id' not in session:
                flash('Please log in first.', 'warning')
                return redirect(url_for('login'))

            user = User.query.get(session['user_id'])

            if (
                not user
                or not user.is_active
                or not is_configured_admin(user)
            ):
                flash(
                    'Access denied. Admin privileges required.',
                    'danger'
                )
                return redirect(url_for('index'))

            return f(*args, **kwargs)

        return decorated_function

    # ==========================================
    # ADMIN ROUTES
    # ==========================================

    from sqlalchemy import func
    import csv
    import io
    from flask import Response

    @app.route('/admin/dashboard')
    @admin_required
    def admin_dashboard():

        # ---------------- USER STATISTICS ----------------

        total_users = User.query.count()

        total_donors = User.query.filter_by(
            role='donor'
        ).count()

        total_organizations = Organization.query.count()

        verified_organizations = Organization.query.filter_by(
            is_verified=True
        ).count()

        pending_organizations = Organization.query.filter_by(
            is_verified=False
        ).count()

        pending_orgs = Organization.query.filter_by(
            is_verified=False
        ).order_by(
            Organization.created_at.desc()
        ).all()

        users_list = User.query.order_by(
            User.created_at.desc()
        ).limit(10).all()

        # ---------------- DONATION STATISTICS ----------------

        total_donations = Donation.query.count()

        available_donations = Donation.query.filter_by(
            status='available'
        ).count()

        requested_donations = Donation.query.filter_by(
            status='requested'
        ).count()

        accepted_donations = Donation.query.filter_by(
            status='accepted'
        ).count()

        in_transit_donations = Donation.query.filter_by(
            status='in_transit'
        ).count()

        completed_donations = Donation.query.filter_by(
            status='completed'
        ).count()

        cancelled_donations = Donation.query.filter_by(
            status='cancelled'
        ).count()

        expired_donations = Donation.query.filter_by(
            status='expired'
        ).count()

        food_donations = Donation.query.filter_by(
            category='food'
        ).count()

        clothes_donations = Donation.query.filter_by(
            category='clothes'
        ).count()

        # ---------------- COMMUNITY IMPACT ----------------

        completed_food = Donation.query.filter_by(
            category='food',
            status='completed'
        ).all()

        completed_clothes = Donation.query.filter_by(
            category='clothes',
            status='completed'
        ).all()

        total_food_kg = sum(
            float(d.quantity or 0)
            for d in completed_food
        )

        total_clothes_pcs = sum(
            float(d.quantity or 0)
            for d in completed_clothes
        )

        # ---------------- REPORTS ----------------

        recent_reports = ReportFeedback.query.order_by(
            ReportFeedback.created_at.desc()
        ).limit(5).all()

        pending_reports_count = ReportFeedback.query.filter_by(
            status='pending'
        ).count()

        resolved_reports_count = ReportFeedback.query.filter_by(
            status='resolved'
        ).count()

        dismissed_reports_count = ReportFeedback.query.filter_by(
            status='dismissed'
        ).count()

        # ---------------- DONOR OF THE MONTH ----------------
        current_month = datetime.utcnow().month
        current_year = datetime.utcnow().year
        now = datetime.utcnow()
        donor_of_month = get_donor_of_month()
        donor_month_name = now.strftime('%B %Y')

        # ---------------- TOP DONORS ----------------

        top_donors = (
            db.session.query(
                User,
                func.count(Donation.id).label('donation_count')
            )
            .join(Donation, Donation.donor_id == User.id)
            .filter(Donation.status == 'completed')
            .group_by(User.id)
            .order_by(func.count(Donation.id).desc())
            .limit(5)
            .all()
        )

        # ---------------- MONTHLY ANALYTICS ----------------

        monthly_stats = []

        for month in range(1, 13):

            month_count = Donation.query.filter(
                func.extract(
                    'month', Donation.created_at
                ) == month,
                func.extract(
                    'year', Donation.created_at
                ) == current_year
            ).count()

            monthly_stats.append(month_count)

        # ---------------- DASHBOARD ----------------

        return render_template(
            'admin_dashboard.html',

            total_users=total_users,
            total_donors=total_donors,

            total_organizations=total_organizations,
            verified_organizations=verified_organizations,
            pending_organizations=pending_organizations,

            total_orgs=total_organizations,
            pending_orgs=pending_orgs,

            total_donations=total_donations,

            available_donations=available_donations,
            requested_donations=requested_donations,
            accepted_donations=accepted_donations,
            in_transit_donations=in_transit_donations,
            completed_donations=completed_donations,
            cancelled_donations=cancelled_donations,
            expired_donations=expired_donations,

            food_donations=food_donations,
            clothes_donations=clothes_donations,

            total_food_kg=total_food_kg,
            total_clothes_pcs=total_clothes_pcs,

            recent_reports=recent_reports,
            users_list=users_list,

            pending_reports_count=pending_reports_count,
            resolved_reports_count=resolved_reports_count,
            dismissed_reports_count=dismissed_reports_count,

            donor_of_month=donor_of_month,
            donor_month_name=donor_month_name,
            top_donors=top_donors,
            monthly_stats=monthly_stats
        )

    # ==========================================
    # ADMIN RECORDS - DASHBOARD CARDS
    # ==========================================

    @app.route('/admin/records/<record_type>')
    @admin_required
    def admin_records(record_type):

        # Your existing admin_records code here
        records = []

        allowed_types = [
            'users',
            'donors',
            'organizations',
            'verified_orgs',
            'pending_orgs',
            'donations',
            'available',
            'requested',
            'accepted',
            'in_transit',
            'completed',
            'cancelled',
            'expired',
            'food',
            'clothes',
            'reports'
        ]

        if record_type not in allowed_types:
            flash('Invalid record type.', 'danger')
            return redirect(url_for('admin_dashboard'))

        if record_type == 'users':
            records = User.query.order_by(
                User.created_at.desc()
            ).all()

        elif record_type == 'donors':
            records = User.query.filter_by(
                role='donor'
            ).order_by(User.created_at.desc()).all()

        elif record_type == 'organizations':
            records = Organization.query.order_by(
                Organization.created_at.desc()
            ).all()

        elif record_type == 'verified_orgs':
            records = Organization.query.filter_by(
                is_verified=True
            ).all()

        elif record_type == 'pending_orgs':
            records = Organization.query.filter_by(
                is_verified=False
            ).all()

        elif record_type == 'donations':
            records = Donation.query.order_by(
                Donation.created_at.desc()
            ).all()

        elif record_type in [
            'available',
            'requested',
            'accepted',
            'in_transit',
            'completed',
            'cancelled',
            'expired'
        ]:
            records = Donation.query.filter_by(
                status=record_type
            ).order_by(Donation.created_at.desc()).all()

        elif record_type == 'food':
            records = Donation.query.filter_by(
                category='food'
            ).order_by(Donation.created_at.desc()).all()

        elif record_type == 'clothes':
            records = Donation.query.filter_by(
                category='clothes'
            ).order_by(Donation.created_at.desc()).all()

        elif record_type == 'reports':
            records = ReportFeedback.query.order_by(
                ReportFeedback.created_at.desc()
            ).all()

        return render_template(
            'admin_records.html',
            records=records,
            record_type=record_type
        )

    # ==========================================
    # ADMIN USER MANAGEMENT
    # ==========================================

    @app.route('/admin/users')
    @admin_required
    def admin_users():

        search = request.args.get(
            'search', ''
        ).strip()

        role_filter = request.args.get(
            'role', ''
        ).strip()

        status_filter = request.args.get(
            'status', ''
        ).strip()

        query = User.query

        if search:
            query = query.filter(
                db.or_(
                    User.full_name.ilike(f'%{search}%'),
                    User.email.ilike(f'%{search}%'),
                    User.phone.ilike(f'%{search}%')
                )
            )

        if role_filter:
            query = query.filter_by(role=role_filter)

        if status_filter == 'active':
            query = query.filter_by(is_active=True)

        elif status_filter == 'inactive':
            query = query.filter_by(is_active=False)

        users = query.order_by(
            User.created_at.desc()
        ).all()

        return render_template(
            'admin_records.html',
            records=users,
            record_type='users',
            search=search,
            role_filter=role_filter,
            status_filter=status_filter
        )

    # ==========================================
    # ADMIN ORGANIZATION MANAGEMENT
    # ==========================================

    @app.route('/admin/organizations')
    @admin_required
    def admin_organizations():

        search = request.args.get(
            'search', ''
        ).strip()

        verification_filter = request.args.get(
            'verification', ''
        ).strip()

        query = Organization.query

        if search:
            query = query.filter(
                Organization.org_name.ilike(
                    f'%{search}%'
                )
            )

        if verification_filter == 'verified':
            query = query.filter_by(is_verified=True)

        elif verification_filter == 'pending':
            query = query.filter_by(is_verified=False)

        organizations = query.order_by(
            Organization.created_at.desc()
        ).all()

        return render_template(
            'admin_records.html',
            records=organizations,
            record_type='organizations',
            search=search,
            verification_filter=verification_filter
        )

    # ==========================================
    # ADMIN DONATION MANAGEMENT
    # ==========================================

    @app.route('/admin/donations')
    @admin_required
    def admin_donations():

        search = request.args.get(
            'search', ''
        ).strip()

        status_filter = request.args.get(
            'status', ''
        ).strip()

        category_filter = request.args.get(
            'category', ''
        ).strip()

        query = Donation.query

        if search:
            query = query.filter(
                Donation.title.ilike(
                    f'%{search}%'
                )
            )

        if status_filter:
            query = query.filter_by(
                status=status_filter
            )

        if category_filter:
            query = query.filter_by(
                category=category_filter
            )

        donations = query.order_by(
            Donation.created_at.desc()
        ).all()

        return render_template(
            'admin_records.html',
            records=donations,
            record_type='donations',
            search=search,
            status_filter=status_filter,
            category_filter=category_filter
        )

    # ==========================================
    # ADMIN DONOR ANALYTICS
    # ==========================================

    @app.route('/admin/donor-analytics')
    @admin_required
    def admin_donor_analytics():

        donors = (
            db.session.query(
                User,
                func.count(Donation.id).label('donation_count'),
                func.coalesce(
                    func.sum(Donation.quantity), 0
                ).label('total_quantity')
            )
            .outerjoin(
                Donation,
                Donation.donor_id == User.id
            )
            .filter(User.role == 'donor')
            .group_by(User.id)
            .order_by(
                func.count(Donation.id).desc()
            )
            .all()
        )

        return render_template(
            'admin_records.html',
            records=donors,
            record_type='donor_analytics'
        )

    # ==========================================
    # ADMIN CSV EXPORT
    # ==========================================

    @app.route('/admin/export-donations')
    @admin_required
    def admin_export_donations():

        donations = Donation.query.order_by(
            Donation.created_at.desc()
        ).all()

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            'Donation ID',
            'Title',
            'Category',
            'Quantity',
            'Unit',
            'Status',
            'Donor',
            'City',
            'Created At',
            'Completed At'
        ])

        for donation in donations:

            donor = User.query.get(
                donation.donor_id
            )

            writer.writerow([
                donation.id,
                donation.title,
                donation.category,
                donation.quantity,
                donation.quantity_unit,
                donation.status,
                donor.full_name if donor else 'Unknown',
                donation.city,
                donation.created_at,
                donation.completed_at
            ])

        output.seek(0)

        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={
                'Content-Disposition':
                'attachment; filename=share_and_reuse_donations.csv'
            }
        )

    # ==========================================
    # VERIFY ORGANIZATION
    # ==========================================

    @app.route('/admin/verify-org/<int:org_id>', methods=['POST'])
    @admin_required
    def admin_verify_org(org_id):

        org = Organization.query.get_or_404(org_id)

        action = request.form.get(
            'action', 'approve'
        )

        if action == 'approve':
            org.is_verified = True
            org.verified_at = datetime.utcnow()

            flash(
                f'{org.org_name} has been approved successfully.',
                'success'
            )

        elif action == 'reject':
            org.is_verified = False
            org.verified_at = None

            flash(
                f'{org.org_name} verification has been rejected.',
                'warning'
            )

        else:
            flash('Invalid verification action.', 'danger')

        db.session.commit()

        return redirect(url_for('admin_dashboard'))

    # ==========================================
    # ACTIVATE / DEACTIVATE USER
    # ==========================================

    @app.route('/admin/toggle-user/<int:user_id>', methods=['POST'])
    @admin_required
    def admin_toggle_user(user_id):

        user = User.query.get_or_404(user_id)

        if user.role == 'admin':
            flash(
                'Admin accounts cannot be suspended.',
                'danger'
            )
            return redirect(url_for('admin_dashboard'))

        user.is_active = not user.is_active

        if user.is_active:
            flash(
                f'{user.full_name} has been activated.',
                'success'
            )
        else:
            flash(
                f'{user.full_name} has been suspended.',
                'warning'
            )

        db.session.commit()

        return redirect(url_for('admin_dashboard'))

    # ==========================================
    # RESOLVE / DISMISS REPORT
    # ==========================================

    @app.route('/admin/resolve-report/<int:report_id>', methods=['POST'])
    @admin_required
    def admin_resolve_report(report_id):

        report = ReportFeedback.query.get_or_404(
            report_id
        )

        action = request.form.get('action')
        admin_response = request.form.get(
            'admin_response', ''
        ).strip()

        if action == 'resolve':
            report.status = 'resolved'
            report.admin_response = admin_response

            flash(
                'Report resolved successfully.',
                'success'
            )

        elif action == 'dismiss':
            report.status = 'dismissed'
            report.admin_response = admin_response

            flash(
                'Report dismissed successfully.',
                'warning'
            )

        else:
            flash('Invalid report action.', 'danger')
            return redirect(url_for('admin_dashboard'))

        db.session.commit()

        return redirect(url_for('admin_dashboard'))

    
    # ==========================================
    # ADMIN REPORT MANAGEMENT
    # ==========================================

    @app.route('/admin/reports', methods=['GET'])
    @admin_required
    def admin_reports():
        status_filter = request.args.get('status', '').strip()
        report_type_filter = request.args.get('report_type', '').strip()

        query = ReportFeedback.query

        if status_filter:
            query = query.filter_by(status=status_filter)

        if report_type_filter:
            query = query.filter_by(report_type=report_type_filter)

        reports = query.order_by(
            ReportFeedback.created_at.desc()
        ).all()

        return render_template(
            'admin_records.html',
            records=reports,
            record_type='reports',
            status_filter=status_filter,
            report_type_filter=report_type_filter
        )
    # ==========================================
    # REPORTING & COMPLAINTS
    # ==========================================

    @app.route('/report/new', methods=['GET', 'POST'])
    @login_required
    def report_issue():

        if request.method == 'POST':

            report_type = request.form.get(
                'report_type', 'complaint'
            )

            subject = request.form.get(
                'subject', ''
            ).strip()

            message = request.form.get(
                'message', ''
            ).strip()

            donation_id = request.form.get(
                'donation_id'
            )

            report = ReportFeedback(
                reporter_id=session['user_id'],
                donation_id=(
                    int(donation_id)
                    if donation_id
                    else None
                ),
                report_type=report_type,
                subject=subject,
                message=message,
                status='pending'
            )

            db.session.add(report)
            db.session.commit()

            flash(
                'Your report/feedback has been submitted to the admin team.',
                'success'
            )

            return redirect(url_for('index'))

        donation_id = request.args.get(
            'donation_id'
        )

        return render_template(
            'report_issue.html',
            donation_id=donation_id
        )

    # ==========================================
    # JSON API - ORGANIZATION LOCATIONS
    # ==========================================

    @app.route('/api/organizations/locations')
    def api_org_locations():

        orgs = Organization.query.join(User).filter(
            Organization.is_verified == True,
            User.is_active == True
        ).all()

        return jsonify(
            [org.to_dict() for org in orgs]
        )

    # ==========================================
    # JSON API - DONATION LOCATIONS
    # ==========================================

    @app.route('/api/donations/locations')
    @login_required
    @role_required(['organization'])
    def api_donation_locations():
        org = Organization.query.filter_by(user_id=session['user_id']).first_or_404()
        if not org.is_verified:
            return jsonify(error='Your organization must be verified to view pickup locations.'), 403

        donations = Donation.query.filter_by(
            status='available'
        ).all()

        data = []

        for d in donations:

            data.append({
                'id': d.id,
                'title': d.title,
                'category': d.category,
                'quantity': f"{d.quantity} {d.quantity_unit}",
                'latitude': d.latitude,
                'longitude': d.longitude,
                'address': d.pickup_address,
                'city': d.city,
                'image_url': d.image_url,
                'is_urgent': (
                    d.food_detail.is_urgent
                    if d.food_detail
                    else False
                )
            })

        return jsonify(data)

    # ==========================================
    # RETURN FLASK APP
    # ==========================================

    return app


# ==========================================
# VERCEL ENTRY POINT
# ==========================================

app = create_app(LocalConfig if __name__ == '__main__' else Config)

if __name__ == "__main__":
    app.run(  
        debug=app.config.get('DEBUG', False),
        use_reloader=False,
        host='0.0.0.0',
        port=5000
    )

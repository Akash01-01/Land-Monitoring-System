from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import login_user, logout_user, login_required, current_user
from ..models import User, PasswordResetOTP, ContactForm
from .. import db, mail
from flask_mail import Message
from random import randint
from datetime import datetime, timedelta
import re
import os
import string
import random

bp = Blueprint('auth', __name__)

# Constants
OTP_EXPIRY_MINUTES = 10
PASSWORD_MIN_LENGTH = 8

def is_valid_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def is_strong_password(password):
    if len(password) < PASSWORD_MIN_LENGTH:
        return False
    if not re.search(r'[A-Z]', password):
        return False
    if not re.search(r'[a-z]', password):
        return False
    if not re.search(r'[0-9]', password):
        return False
    return True

def send_otp_to_email(email):
    otp = str(randint(100000, 999999))
    expires_at = datetime.utcnow() + timedelta(minutes=OTP_EXPIRY_MINUTES)

    PasswordResetOTP.query.filter_by(email=email).delete()
    
    otp_record = PasswordResetOTP(
        email=email, 
        otp=otp, 
        expires_at=expires_at,
        attempts=0
    )
    db.session.add(otp_record)
    db.session.commit()

    msg = Message(
        'Your Password Reset OTP',
        sender=current_app.config['MAIL_DEFAULT_SENDER'],
        recipients=[email]
    )
    msg.body = f'''
    Your OTP for password reset is: {otp}
    Valid for {OTP_EXPIRY_MINUTES} minutes.
    
    If you didn't request this, please ignore this email.
    '''
    mail.send(msg)

@bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        errors = []
        if not username or len(username) < 3:
            errors.append('Username must be at least 3 characters')
        if not is_valid_email(email):
            errors.append('Invalid email format')
        if password != confirm_password:
            errors.append('Passwords do not match')
        if not is_strong_password(password):
            errors.append(f'Password must be at least {PASSWORD_MIN_LENGTH} characters with uppercase, lowercase, and numbers')

        if errors:
            for error in errors:
                flash(error, 'error')
            return redirect(url_for('auth.register'))

        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'error')
            return redirect(url_for('auth.register'))

        new_user = User(
            username=username,
            email=email,
            password=generate_password_hash(password),
            is_admin=False
        )
        db.session.add(new_user)
        db.session.commit()

        flash('Registration successful! Please login', 'success')
        return redirect(url_for('auth.login'))

    return redirect(url_for('landing'))

@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        remember = request.form.get('remember') == 'on'

        user = User.query.filter_by(email=email).first()

        if not user or not check_password_hash(user.password, password):
            # Check if request wants JSON response (for AJAX)
            if request.headers.get('Accept') == 'application/json':
                return jsonify({'success': False, 'message': 'Invalid email or password'}), 400
            flash('Invalid email or password', 'error')
            return redirect(url_for('auth.login'))

        login_user(user, remember=remember)
        
        # Check if request wants JSON response (for AJAX)
        if request.headers.get('Accept') == 'application/json':
            next_page = request.args.get('next')
            redirect_url = next_page or url_for('dashboard.index')
            return jsonify({'success': True, 'message': 'Login successful!', 'redirect_url': redirect_url})
        
        flash('Login successful!', 'success')
        next_page = request.args.get('next')
        return redirect(next_page or url_for('dashboard.index'))

    return render_template('login.html')


@bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    email = request.form.get('email', '').strip().lower()
    
    if not email:
        return jsonify({'success': False, 'message': 'Email is required'}), 400
    
    if not is_valid_email(email):
        return jsonify({'success': False, 'message': 'Invalid email format'}), 400
    
    # Check if user exists
    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'success': False, 'message': 'Email not found'}), 404
    
    try:
        # Send OTP to email
        send_otp_to_email(email)
        return jsonify({
            'success': True, 
            'message': 'OTP sent to your email',
            'email': email
        })
    except Exception as e:
        print(f"Error sending email: {str(e)}")
        # More detailed error information
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'Failed to send OTP: {str(e)}'}), 500

@bp.route('/verify-otp', methods=['POST'])
def verify_otp():
    email = request.form.get('email', '').strip().lower()
    otp = request.form.get('otp', '').strip()

    if not email or not otp:
        return jsonify({'success': False, 'message': 'Email and OTP are required'}), 400

    otp_record = PasswordResetOTP.query.filter_by(email=email).first()

    if not otp_record or otp_record.otp != otp:
        if otp_record:
            otp_record.attempts += 1
            if otp_record.attempts >= 3:
                PasswordResetOTP.query.filter_by(email=email).delete()
                db.session.commit()
                return jsonify({'success': False, 'message': 'Too many failed attempts. Please request a new OTP.'}), 400
            else:
                db.session.commit()
        return jsonify({'success': False, 'message': 'Invalid OTP'}), 400
        
    if otp_record.expires_at < datetime.utcnow():
        PasswordResetOTP.query.filter_by(email=email).delete()
        db.session.commit()
        return jsonify({'success': False, 'message': 'OTP expired. Please request a new one.'}), 400

    return jsonify({
        'success': True,
        'message': 'OTP verified successfully!',
        'email': email
    })

@bp.route('/reset-password', methods=['POST'])
def reset_password():
    email = request.form.get('email', '').strip().lower()
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not email or not new_password or not confirm_password:
        return jsonify({'success': False, 'message': 'All fields are required'}), 400
        
    if new_password != confirm_password:
        return jsonify({'success': False, 'message': 'Passwords do not match'}), 400
        
    if not is_strong_password(new_password):
        return jsonify({
            'success': False, 
            'message': f'Password must be at least {PASSWORD_MIN_LENGTH} characters with uppercase, lowercase, and numbers'
        }), 400

    otp_record = PasswordResetOTP.query.filter_by(email=email).first()
    if not otp_record:
        return jsonify({'success': False, 'message': 'Invalid or expired password reset link'}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'success': False, 'message': 'User not found'}), 404

    user.password = generate_password_hash(new_password)
    PasswordResetOTP.query.filter_by(email=email).delete()
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Password updated successfully! Please login with your new password.'
    })

@bp.route('/reset-password/<email>', methods=['GET', 'POST'])
def reset_password_page(email):
    otp_record = PasswordResetOTP.query.filter_by(email=email).first()
    if not otp_record:
        flash('Invalid or expired password reset link', 'error')
        return redirect(url_for('auth.forgot_password'))

    if request.method == 'POST':
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        
        if not new_password or not confirm_password:
            flash('Both password fields are required', 'error')
            return redirect(f'/reset-password/{email}')
            
        if new_password != confirm_password:
            flash('Passwords do not match', 'error')
            return redirect(f'/reset-password/{email}')
            
        if not is_strong_password(new_password):
            flash(f'Password must be at least {PASSWORD_MIN_LENGTH} characters with uppercase, lowercase, and numbers', 'error')
            return redirect(f'/reset-password/{email}')

        user = User.query.filter_by(email=email).first()
        if user:
            user.password = generate_password_hash(new_password)
            PasswordResetOTP.query.filter_by(email=email).delete()
            db.session.commit()
            flash('Password updated successfully! Please login with your new password', 'success')
            return redirect(url_for('auth.login'))
        
        flash('User not found', 'error')
        return redirect(url_for('auth.login'))

    return render_template('reset_password.html', email=email)

@bp.route('/api/reset-password', methods=['POST'])
def api_reset_password():
    data = request.get_json()
    email = data.get('email', '').strip().lower()
    new_password = data.get('new_password', '')
    confirm_password = data.get('confirm_password', '')
    
    if not email or not new_password or not confirm_password:
        return jsonify({'success': False, 'message': 'All fields are required'}), 400
        
    if new_password != confirm_password:
        return jsonify({'success': False, 'message': 'Passwords do not match'}), 400
        
    if not is_strong_password(new_password):
        return jsonify({
            'success': False, 
            'message': f'Password must be at least {PASSWORD_MIN_LENGTH} characters with uppercase, lowercase, and numbers'
        }), 400

    otp_record = PasswordResetOTP.query.filter_by(email=email).first()
    if not otp_record:
        return jsonify({'success': False, 'message': 'Invalid or expired password reset link'}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'success': False, 'message': 'User not found'}), 404

    user.password = generate_password_hash(new_password)
    PasswordResetOTP.query.filter_by(email=email).delete()
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Password updated successfully!',
        'redirect': url_for('auth.login')
    })

@bp.route('/contact', methods=['POST'])
def contact_form():
    try:
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        feedback = request.form.get('feedback', '').strip()
        
        if not all([name, email, phone, feedback]):
            return jsonify({'success': False, 'message': 'All fields are required'}), 400
        
        if not is_valid_email(email):
            return jsonify({'success': False, 'message': 'Invalid email format'}), 400
        
        # Create contact entry in database
        contact_entry = ContactForm(
            name=name,
            email=email,
            phone=phone,
            feedback=feedback,
            created_at=datetime.utcnow()
        )
        
        db.session.add(contact_entry)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Thank you for your message. We will get back to you soon.'
        })
        
    except Exception as e:
        print(f"Contact form error: {str(e)}")
        return jsonify({'success': False, 'message': 'An error occurred'}), 500

@bp.route('/admin/feedback')
@login_required
def admin_feedback():
    if not current_user.is_admin:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('dashboard.index'))
    
    # Get all feedback with pagination
    page = request.args.get('page', 1, type=int)
    feedback_list = ContactForm.query.order_by(ContactForm.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    
    return render_template('admin/admin_feedback.html', feedback_list=feedback_list)

@bp.route('/admin/feedback/delete/<int:feedback_id>')
@login_required
def delete_feedback(feedback_id):
    if not current_user.is_admin:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('dashboard.index'))
    
    feedback = ContactForm.query.get_or_404(feedback_id)
    db.session.delete(feedback)
    db.session.commit()
    flash('Feedback deleted successfully!', 'success')
    return redirect(url_for('main.admin_feedback'))

@bp.route('/logout')
@login_required
def logout():
    # Clean up streams before logout
    from app.stream_manager import stream_manager
    stream_manager.stop_all_streams()
    
    logout_user()
    # Redirect to landing page after logout, not to login.html
    return redirect(url_for('landing'))

from flask import Blueprint, render_template, request, flash, redirect, url_for, send_file, abort, jsonify
from flask_login import login_required, current_user, logout_user
from flask_mail import Message
from ..models import Camera, Section, User, ContactForm, Notification
from ..motion_notification_service import MotionNotificationService
from .. import db, mail
from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta
import os

bp = Blueprint('dashboard', __name__)

# Admin Feedback Section
@bp.route('/admin_feedback')
@login_required
def admin_feedback():
    if not current_user.is_admin:
        return "Unauthorized", 403
    feedbacks = ContactForm.query.order_by(ContactForm.created_at.desc()).all()
    return render_template('admin/admin_feedback.html', feedbacks=feedbacks)

# Logout route for proper session handling
@bp.route('/logout')
def logout():
    logout_user()
    flash('Logged out successfully!')
    return redirect(url_for('landing'))

# TEMPORARY: Promote a user to admin by email
@bp.route('/make_admin/<email>')
def make_admin(email):
    user = User.query.filter_by(email=email).first()
    if not user:


        return f"User with email {email} not found", 404
    user.is_admin = True
    db.session.commit()
    return f"User {email} promoted to admin!"


# Dashboard index route for login redirect
@bp.route('/')
@bp.route('/index')
@login_required
def index():
    # Redirect to appropriate dashboard based on user type
    if current_user.is_admin:
        return redirect(url_for('dashboard.admin_dashboard'))
    else:
        return redirect(url_for('dashboard.client_dashboard'))


# Admin view for contact form submissions
@bp.route('/contact_submissions')
@login_required
def contact_submissions():
    if not current_user.is_admin:
        return "Unauthorized", 403
    contacts = ContactForm.query.order_by(ContactForm.created_at.desc()).all()
    return render_template('admin/contact_submissions.html', contacts=contacts)

# Route to handle AJAX reply to contact form
@bp.route('/reply_contact', methods=['POST'])
@login_required
def reply_contact():
    if not current_user.is_admin:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    data = request.get_json()
    email = data.get('email')
    subject = data.get('subject')
    message = data.get('message')
    if not email or not subject or not message:
        return jsonify({'success': False, 'error': 'Missing fields'}), 400
    try:
        msg = Message(subject=subject, recipients=[email], body=message)
        mail.send(msg)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        return "Unauthorized", 403
    user_count = User.query.filter_by(is_admin=False).count()
    camera_count = Camera.query.count()
    section_count = Section.query.count()
    contact_count = ContactForm.query.count()
    sections = Section.query.options(db.joinedload(Section.cameras)).all()
    cameras = Camera.query.all()
    cameras_serialized = []
    for cam in cameras:
        # Try all possible stream fields for maximum compatibility
        stream_url = (
            getattr(cam, 'stream_url', None)
            or getattr(cam, 'rtsp_url', None)
            or getattr(cam, 'http_url', None)
            or getattr(cam, 'video_url', None)
        )
        # Flask endpoint for fallback
        stream_endpoint = url_for('stream.stream_camera', camera_id=cam.id)
        cameras_serialized.append({
            'id': cam.id,
            'name': cam.name,
            'sections': [{'name': s.name} for s in cam.sections],
            'stream_url': stream_url,
            'stream_endpoint': stream_endpoint
        })
    return render_template(
        'admin/dashboard.html',
        user_count=user_count,
        camera_count=camera_count,
        section_count=section_count,
        contact_count=contact_count,
        sections=sections,
        cameras=cameras,
        cameras_serialized=cameras_serialized
    )

@bp.route('/client_dashboard')
@login_required
def client_dashboard():
    if current_user.is_admin:
        return "Unauthorized", 403

    sections = current_user.sections  # many-to-many relationship
    # Calculate total cameras for the client
    total_cameras = sum(len(section.cameras) for section in sections)
    return render_template('client/dashboard.html', sections=sections, total_cameras=total_cameras)

@bp.route('/client_notifications')
@login_required
def client_notifications():
    if current_user.is_admin:
        return "Unauthorized", 403
    
    # Get all notifications for the current user, ordered by newest first
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    
    return render_template('client/notifications.html', notifications=notifications)

@bp.route('/motion_notifications')
@login_required 
def motion_notifications():
    """Get recent motion notifications for the current user"""
    if current_user.is_admin:
        return "Unauthorized", 403
    
    motion_notifications = MotionNotificationService.get_user_motion_notifications(
        current_user.id, 
        limit=20
    )
    
    return render_template('client/motion_notifications.html', 
                         motion_notifications=motion_notifications)

@bp.route('/mark_motion_read', methods=['POST'])
@login_required
def mark_motion_read():
    """Mark all motion notifications as read for the current user"""
    if current_user.is_admin:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    try:
        MotionNotificationService.mark_motion_notifications_read(current_user.id)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/clear_all_notifications', methods=['POST'])
@login_required
def clear_all_notifications():
    """Clear all notifications for the current user"""
    try:
        # Delete all notifications for the current user
        deleted_count = Notification.query.filter_by(user_id=current_user.id).delete()
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'Cleared {deleted_count} notifications',
            'count': deleted_count
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/clear_motion_notifications', methods=['POST'])
@login_required
def clear_motion_notifications():
    """Clear only motion notifications for the current user"""
    if current_user.is_admin:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    try:
        # Delete only motion notifications
        deleted_count = Notification.query.filter_by(
            user_id=current_user.id,
            notification_type='urgent'
        ).filter(
            Notification.title.like('%Motion%')
        ).delete(synchronize_session=False)
        
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'Cleared {deleted_count} motion notifications',
            'count': deleted_count
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/get_unread_motion_count')
@login_required
def get_unread_motion_count():
    """Get count of unread motion notifications for the current user"""
    if current_user.is_admin:
        return jsonify({'count': 0})
    
    try:
        count = Notification.query.filter_by(
            user_id=current_user.id,
            notification_type='urgent',
            is_read=False
        ).filter(
            Notification.title.like('%Motion%')
        ).count()
        
        return jsonify({'count': count})
    except Exception as e:
        return jsonify({'count': 0, 'error': str(e)})

@bp.route('/add_camera', methods=['GET', 'POST'])
@login_required
def add_camera():
    if not current_user.is_admin:
        return "Unauthorized", 403

    if request.method == 'POST':
        name = request.form['name']
        rtsp_url = request.form['rtsp_url']

        if not name or not rtsp_url:
            flash('All fields are required!')
            return redirect(url_for('dashboard.add_camera'))

        new_camera = Camera(name=name, rtsp_url=rtsp_url)
        db.session.add(new_camera)
        db.session.commit()

        flash('Camera added successfully!')
        return redirect(url_for('dashboard.add_camera'))

    return render_template('admin/add_camera.html')

@bp.route('/add_section', methods=['GET', 'POST'])
@login_required
def add_section():
    if not current_user.is_admin:
        return "Unauthorized", 403

    # Get all cameras (not just unassigned ones)
    cameras = Camera.query.all()

    if request.method == 'POST':
        name = request.form['name']
        selected_camera_ids = request.form.getlist('camera_ids')
        selected_cameras = Camera.query.filter(Camera.id.in_(selected_camera_ids)).all()

        section = Section(name=name, cameras=selected_cameras)
        db.session.add(section)
        db.session.commit()

        flash('Section added successfully!')
        return redirect(url_for('dashboard.add_section'))

    return render_template('admin/add_section.html', cameras=cameras)


@bp.route('/assign_section', methods=['GET', 'POST'])
@login_required
def assign_section():
    if not current_user.is_admin:
        return "Unauthorized", 403

    users = User.query.filter_by(is_admin=False).all()
    sections = Section.query.all()

    if request.method == 'POST':
        user_id = request.form['user_id']
        section_ids = request.form.getlist('section_ids')

        # Check if any sections were selected
        if not section_ids:
            flash('Please select at least one section to assign.', 'error')
            return redirect(url_for('dashboard.assign_section'))

        user = User.query.get(user_id)
        user.sections = Section.query.filter(Section.id.in_(section_ids)).all()

        db.session.commit()

        flash('Sections assigned successfully!')
        return redirect(url_for('dashboard.assign_section'))

    return render_template('admin/assign_section.html', users=users, sections=sections)

@bp.route('/cameras')
@login_required
def view_cameras():
    if not current_user.is_admin:
        return "Unauthorized", 403

    cameras = Camera.query.all()
    return render_template('admin/view_cameras.html', cameras=cameras)

@bp.route('/sections')
@login_required
def view_sections():
    if not current_user.is_admin:
        return "Unauthorized", 403

    sections = Section.query.all()
    return render_template('admin/view_sections.html', sections=sections)

@bp.route('/assignments')
@login_required
def view_assignments():
    if not current_user.is_admin:
        return "Unauthorized", 403

    users = User.query.filter_by(is_admin=False).all()
    return render_template('admin/view_assignments.html', users=users)

@bp.route('/edit_camera/<int:cam_id>', methods=['GET', 'POST'])
def edit_camera(cam_id):
    camera = Camera.query.get_or_404(cam_id)
    if request.method == 'POST':
        camera.name = request.form['name']
        camera.rtsp_url = request.form['rtsp_url']
        db.session.commit()
        flash('Camera updated successfully')
        return redirect(url_for('dashboard.view_cameras'))
    return render_template('admin/edit_camera.html', camera=camera)

@bp.route('/delete_camera/<int:cam_id>')
def delete_camera(cam_id):
    camera = Camera.query.get_or_404(cam_id)
    db.session.delete(camera)
    db.session.commit()
    flash('Camera deleted')
    return redirect(url_for('dashboard.view_cameras'))

@bp.route('/edit_section/<int:section_id>', methods=['GET', 'POST'])
@login_required
def edit_section(section_id):
    if not current_user.is_admin:
        return "Unauthorized", 403

    section = Section.query.get_or_404(section_id)

    # Get unassigned cameras + already assigned to this section
    all_cameras = Camera.query.all()
    assigned_camera_ids = [
        cam.id for sec in Section.query.all() if sec.id != section.id for cam in sec.cameras
    ]
    available_cameras = [cam for cam in all_cameras if cam.id not in assigned_camera_ids or cam in section.cameras]

    if request.method == 'POST':
        section.name = request.form['name']
        selected_camera_ids = request.form.getlist('camera_ids')
        section.cameras = Camera.query.filter(Camera.id.in_(selected_camera_ids)).all()

        db.session.commit()
        flash('Section updated successfully!')
        return redirect(url_for('dashboard.view_sections'))

    return render_template('admin/edit_section.html', section=section, cameras=available_cameras)


@bp.route('/delete_section/<int:section_id>')
def delete_section(section_id):
    section = Section.query.get_or_404(section_id)
    db.session.delete(section)
    db.session.commit()
    flash('Section deleted')
    return redirect(url_for('dashboard.view_sections'))

@bp.route('/admin_streams')
@login_required
def admin_streams():
    if not current_user.is_admin:
        return "Unauthorized", 403

    from app.models import Section
    sections = Section.query.all()
    return render_template('admin/stream_all.html', sections=sections)

@bp.route('/client_streams')
@login_required
def client_streams():
    if current_user.is_admin:
        return "Unauthorized", 403

    sections = current_user.sections  # many-to-many relationship
    return render_template('client/stream_client.html', sections=sections)

@bp.route('/add_user', methods=['GET', 'POST'])
@login_required
def add_user():
    if not current_user.is_admin:
        return "Unauthorized", 403

    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        is_admin = request.form.get('is_admin') == 'on'

        existing = User.query.filter_by(email=email).first()
        if existing:
            flash('Email already exists')
            return redirect(url_for('dashboard.add_user'))

        new_user = User(
            username=username,
            email=email,
            password=generate_password_hash(password),
            is_admin=is_admin
        )
        db.session.add(new_user)
        db.session.commit()

        flash('User added successfully!')
        return redirect(url_for('dashboard.add_user'))

    return render_template('admin/add_user.html')

@bp.route('/view_users')
@login_required
def view_users():
    if not current_user.is_admin:
        return "Unauthorized", 403
    
    users = User.query.filter_by(is_admin=False).all()

    return render_template('admin/view_users.html', users=users)

@bp.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
@login_required
def edit_user(user_id):
    if not current_user.is_admin:
        return "Unauthorized", 403

    user = User.query.get_or_404(user_id)
    
    if request.method == 'POST':
        user.username = request.form['username']
        user.email = request.form['email']
        if request.form.get('password'):
            user.password = generate_password_hash(request.form['password'])
        user.is_admin = request.form.get('is_admin') == 'on'
        
        db.session.commit()
        flash('User updated successfully!')
        return redirect(url_for('dashboard.view_users'))
        
    return render_template('admin/edit_user.html', user=user)

@bp.route('/delete_user/<int:user_id>')
@login_required
def delete_user(user_id):
    if not current_user.is_admin:
        return "Unauthorized", 403
        
    user = User.query.get_or_404(user_id)
    if user == current_user:
        flash('Cannot delete your own account')
        return redirect(url_for('dashboard.view_users'))
        
    db.session.delete(user)
    db.session.commit()
    flash('User deleted successfully')
    return redirect(url_for('dashboard.view_users'))


@bp.route('/send_notification', methods=['GET', 'POST'])
@login_required
def send_notification():
    if not current_user.is_admin:
        return "Unauthorized", 403
    
    if request.method == 'POST':
        message = request.form.get('message')
        notification_type = request.form.get('notification_type', 'info')
        recipient_type = request.form.get('recipient_type', 'all')
        
        if not message:
            flash('Message is required', 'error')
            return redirect(url_for('dashboard.send_notification'))
        
        # Get recipients based on selection - only non-admin users (clients)
        if recipient_type == 'all':
            # Send to all non-admin users only
            recipients = User.query.filter_by(is_admin=False).all()
        elif recipient_type == 'specific':
            # Get specific user IDs from form - filter to only non-admin users
            specific_user_ids = request.form.getlist('specific_users')
            if not specific_user_ids:
                flash('Please select at least one user when using specific recipients', 'error')
                return redirect(url_for('dashboard.send_notification'))
            recipients = User.query.filter(User.id.in_(specific_user_ids), User.is_admin == False).all()
        else:
            # Default to all non-admin users
            recipients = User.query.filter_by(is_admin=False).all()
        
        if not recipients:
            flash('No valid recipients found. Notifications are only sent to non-admin users.', 'warning')
            return redirect(url_for('dashboard.send_notification'))
        
        try:
            # Create notifications for each recipient
            for user in recipients:
                notification = Notification(
                    user_id=user.id,
                    title=f'Notification from Admin',
                    message=message,
                    notification_type=notification_type,
                    is_read=False
                )
                db.session.add(notification)
            
            db.session.commit()
            flash(f'Notification sent to {len(recipients)} user(s) successfully!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error sending notification: {str(e)}', 'error')
        
        return redirect(url_for('dashboard.send_notification'))
    
    # Get only non-admin users for recipient selection
    users = User.query.filter_by(is_admin=False).all()
    return render_template('admin/send_notification.html', users=users)


@bp.route('/get_unread_count')
@login_required
def get_unread_count():
    """Get count of unread notifications for the current user"""
    if current_user.is_admin:
        return jsonify({'count': 0})
    
    count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return jsonify({'count': count})


@bp.route('/mark_notification_read/<int:notification_id>', methods=['POST'])
@login_required
def mark_notification_read(notification_id):
    """Mark a specific notification as read"""
    if current_user.is_admin:
        return jsonify({'success': False, 'error': 'Admins cannot mark notifications as read'})
    
    notification = Notification.query.filter_by(id=notification_id, user_id=current_user.id).first()
    if not notification:
        return jsonify({'success': False, 'error': 'Notification not found'})
    
    notification.is_read = True
    db.session.commit()
    return jsonify({'success': True})


# NEW: Fresh User Search Routes - Simple and Direct
@bp.route('/get_all_users')
@login_required
def get_all_users():
    """Get all non-admin users for dropdown"""
    if not current_user.is_admin:
        return jsonify({'users': []})
    
    users = User.query.filter_by(is_admin=False).all()
    return jsonify({
        'users': [
            {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'sections_count': len(user.sections)
            }
            for user in users
        ]
    })

@bp.route('/get_user_cameras/<int:user_id>')
@login_required
def get_user_cameras(user_id):
    """Get cameras for a specific user"""
    if not current_user.is_admin:
        return jsonify({'error': 'Unauthorized'}), 403
    
    user = User.query.get(user_id)
    if not user or user.is_admin:
        return jsonify({'error': 'User not found'}), 404
    
    cameras = []
    for section in user.sections:
        for camera in section.cameras:
            cameras.append({
                'id': camera.id,
                'name': camera.name,
                'section_name': section.name,
                'rtsp_url': camera.rtsp_url if hasattr(camera, 'rtsp_url') else None,
                'stream_url': f'/stream/camera/{camera.id}'
            })
    
    return jsonify({
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email
        },
        'cameras': cameras
    })

@bp.route('/get_all_sections')
@login_required
def get_all_sections():
    """Get all sections with their cameras"""
    if not current_user.is_admin:
        return jsonify({'error': 'Unauthorized'}), 403
    
    from app.models import Section
    sections = Section.query.all()
    
    cameras = []
    for section in sections:
        for camera in section.cameras:
            cameras.append({
                'id': camera.id,
                'name': camera.name,
                'section_name': section.name,
                'rtsp_url': camera.rtsp_url if hasattr(camera, 'rtsp_url') else None,
                'stream_url': f'/stream/camera/{camera.id}'
            })
    
    return jsonify({
        'cameras': cameras
    })

# OLD: These old routes are no longer needed
# @bp.route('/admin_search_users') - replaced by /get_all_users
# @bp.route('/admin_user_cameras') - replaced by /get_user_cameras/<int:user_id>

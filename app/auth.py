# Add this import at the top with your other imports
# Flask and SQLAlchemy imports
from flask import Blueprint, request, jsonify
from .models import ContactForm
from datetime import datetime
from .models import db

# Define Blueprint if not already
bp = Blueprint('auth', __name__)

# Add this route to your auth.py file (add it at the end before the last line)
@bp.route('/contact', methods=['POST'])
def contact_form():
    try:
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        feedback = request.form.get('feedback', '').strip()
        
        if not all([name, email, phone, feedback]):
            return jsonify({'success': False, 'message': 'All fields are required'}), 400
        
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
"""
Database initialization script
Creates tables and initial test users

Passwords are read from environment variables for security:
- ADMIN_PASSWORD: Password for admin user
- USER1_PASSWORD: Password for user1
- USER2_PASSWORD: Password for user2

If not set, will use default values (NOT recommended for production)
"""

import sys
import os
from dotenv import load_dotenv
from datetime import datetime

# Load environment variables from .env file
load_dotenv()

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from app.models import db, User, PromptTemplate, Analysis, AnalysisInput, AnalysisDocument, AnalysisOutput, AnalysisOutputRow
from app.seed_data import SEED_CRITERIA


def init_database():
    """Initialize database with tables and test users"""

    app = create_app()

    with app.app_context():
        print("Initializing database...")

        # Drop all tables (WARNING: This deletes all data!)
        print("Dropping existing tables...")
        db.drop_all()

        # Create all tables
        print("Creating tables...")
        db.create_all()

        # Check if users already exist
        if User.query.first() is not None:
            print("Database already has users. Skipping user creation.")
            print("If you want to reset, delete data/app.db and run this script again.")
            return

        # Get passwords from environment variables
        admin_password = os.getenv('ADMIN_PASSWORD', 'CHANGE_ME_ADMIN')
        user1_password = os.getenv('USER1_PASSWORD', 'CHANGE_ME_USER1')
        user2_password = os.getenv('USER2_PASSWORD', 'CHANGE_ME_USER2')

        # Warn if using default passwords
        if admin_password == 'CHANGE_ME_ADMIN' or user1_password == 'CHANGE_ME_USER1' or user2_password == 'CHANGE_ME_USER2':
            print("\n⚠️  WARNING: Using default passwords!")
            print("   Set ADMIN_PASSWORD, USER1_PASSWORD, USER2_PASSWORD in .env file")
            print("   for secure passwords.\n")

        # Create test users with strong passwords
        print("\nCreating test users...")

        # Admin user
        admin = User(
            username='admin',
            email='admin@ragapp.com',
            is_admin=True,
            is_active=True
        )
        admin.set_password(admin_password)
        db.session.add(admin)
        print("✓ Created admin user")
        print(f"  Username: admin")
        print(f"  Password: {'***' + admin_password[-4:] if len(admin_password) > 4 else '****'}")
        print(f"  Email: admin@ragapp.com")
        print(f"  Is Admin: Yes")

        # Test user 1
        user1 = User(
            username='user1',
            email='user1@ragapp.com',
            is_admin=False,
            is_active=True
        )
        user1.set_password(user1_password)
        db.session.add(user1)
        print("\n✓ Created user1")
        print(f"  Username: user1")
        print(f"  Password: {'***' + user1_password[-4:] if len(user1_password) > 4 else '****'}")
        print(f"  Email: user1@ragapp.com")
        print(f"  Is Admin: No")

        # Test user 2
        user2 = User(
            username='user2',
            email='user2@ragapp.com',
            is_admin=False,
            is_active=True
        )
        user2.set_password(user2_password)
        db.session.add(user2)
        print("\n✓ Created user2")
        print(f"  Username: user2")
        print(f"  Password: {'***' + user2_password[-4:] if len(user2_password) > 4 else '****'}")
        print(f"  Email: user2@ragapp.com")
        print(f"  Is Admin: No")

        # Commit all users
        db.session.commit()

        # Create default prompt templates
        print("\n" + "="*50)
        print("Creating default prompt templates...")
        print("="*50)

        default_templates = [
            {
                'id': 'final-web-search',
                'name': 'Prompt: Final Web Search',
                'text': 'This is a prompt template for web search based criteria generation. You can customize this text to fit your needs.'
            },
            {
                'id': 'academic-research',
                'name': 'Prompt: Academic Research',
                'text': 'This prompt template is designed for academic research papers. Include relevant academic standards and citation requirements.'
            },
            {
                'id': 'technical-analysis',
                'name': 'Prompt: Technical Analysis',
                'text': 'Use this template for technical analysis and documentation. Focus on technical accuracy and implementation details.'
            },
            {
                'id': 'custom-template',
                'name': 'Prompt: Custom Template',
                'text': 'Create your own custom prompt template here. This is a blank template you can modify as needed.'
            }
        ]

        for template_data in default_templates:
            template = PromptTemplate(
                id=template_data['id'],
                name=template_data['name'],
                text=template_data['text']
            )
            db.session.add(template)
            print(f"✓ Created template: {template_data['name']}")

        db.session.commit()

        # Seed default analyses with placeholder criteria for each user
        print("\nSeeding default analyses with generated criteria placeholder...")
        for user in User.query.all():
            seed_default_analysis_for_user(user)
        db.session.commit()

        print("\n" + "="*50)
        print("✅ Database initialization complete!")
        print("="*50)
        print(f"\nCreated {User.query.count()} users:")
        for user in User.query.all():
            admin_status = "Admin" if user.is_admin else "Regular User"
            print(f"  - {user.username} ({user.email}) - {admin_status}")

        print(f"\nCreated {PromptTemplate.query.count()} default prompt templates:")
        for template in PromptTemplate.query.all():
            print(f"  - {template.name} (ID: {template.id})")

        print("\n" + "="*50)
        print("Test Login Credentials:")
        print("="*50)
        print("\nAdmin Account:")
        print("  Username: admin")
        print(f"  Password: {'***' + admin_password[-4:] if len(admin_password) > 4 else '****'}")
        print("\nUser 1:")
        print("  Username: user1")
        print(f"  Password: {'***' + user1_password[-4:] if len(user1_password) > 4 else '****'}")
        print("\nUser 2:")
        print("  Username: user2")
        print(f"  Password: {'***' + user2_password[-4:] if len(user2_password) > 4 else '****'}")
        print("\n💡 Full passwords are in your .env file (not committed to git)")
        print("="*50 + "\n")


DEFAULT_ANALYSIS_NAME = 'Default Analysis'


def seed_default_analysis_for_user(user):
    analysis = Analysis(
        user_id=user.id,
        name=DEFAULT_ANALYSIS_NAME,
        status='completed',
        notes='Seeded default analysis',
        started_at=datetime.utcnow(),
        completed_at=datetime.utcnow(),
    )
    db.session.add(analysis)
    db.session.flush()

    analysis_input = AnalysisInput(analysis_id=analysis.id)
    db.session.add(analysis_input)

    output = AnalysisOutput(
        analysis_id=analysis.id,
        status='completed',
        is_active=True,
        generated_at=datetime.utcnow(),
    )
    db.session.add(output)
    db.session.flush()

    for idx, row in enumerate(SEED_CRITERIA):
        db.session.add(AnalysisOutputRow(
            output_id=output.id,
            handlungsfeld_id=row['handlungsfeldId'],
            handlungsfeld=row['handlungsfeld'],
            kriterium_id=row['kriteriumId'],
            kategorie_kriterium=row['kategorieKriterium'],
            ausschreibungskriterium=row['ausschreibungskriterium'],
            ambitionsniveau_basis=row['ambitionsniveauBasis'],
            ambitionsniveau_gute_praxis=row['ambitionsniveauGutePraxis'],
            ambitionsniveau_vorbild=row['ambitionsniveauVorbild'],
            quelle=row['quelle'],
            status='pending',
            order_index=idx,
        ))


if __name__ == '__main__':
    init_database()

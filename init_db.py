"""Initialize the database with schema and default data."""
import bcrypt
from app import create_app
from models import db, Role, User, Permission


PERMISSIONS = [
    # admin: full access
    ('admin', 'patients', 'read'),
    ('admin', 'patients', 'write'),
    ('admin', 'patients', 'delete'),
    ('admin', 'rdv', 'read'),
    ('admin', 'rdv', 'write'),
    ('admin', 'rdv', 'delete'),
    ('admin', 'billing', 'read'),
    ('admin', 'billing', 'write'),
    ('admin', 'users', 'read'),
    ('admin', 'users', 'write'),
    # medecin
    ('medecin', 'patients', 'read'),
    ('medecin', 'patients', 'write'),
    ('medecin', 'rdv', 'read'),
    ('medecin', 'rdv', 'write'),
    ('medecin', 'rdv', 'delete'),
    ('medecin', 'billing', 'read'),
    # secretaire
    ('secretaire', 'patients', 'read'),
    ('secretaire', 'patients', 'write'),
    ('secretaire', 'rdv', 'read'),
    ('secretaire', 'rdv', 'write'),
    ('secretaire', 'rdv', 'delete'),
]


def _ensure_rdv_columns():
    """Add status columns to rendez_vous if missing (Postgres + SQLite)."""
    from sqlalchemy import inspect, text
    insp = inspect(db.engine)
    cols = {c['name'] for c in insp.get_columns('rendez_vous')}
    with db.engine.begin() as conn:
        if 'fulfilled' not in cols:
            conn.execute(text(
                "ALTER TABLE rendez_vous ADD COLUMN fulfilled BOOLEAN NOT NULL DEFAULT FALSE"
            ))
        if 'fulfilled_at' not in cols:
            conn.execute(text(
                "ALTER TABLE rendez_vous ADD COLUMN fulfilled_at TIMESTAMP"
            ))
        if 'cancelled' not in cols:
            conn.execute(text(
                "ALTER TABLE rendez_vous ADD COLUMN cancelled BOOLEAN NOT NULL DEFAULT FALSE"
            ))
        if 'cancelled_at' not in cols:
            conn.execute(text(
                "ALTER TABLE rendez_vous ADD COLUMN cancelled_at TIMESTAMP"
            ))
        if 'medecin_id' not in cols:
            conn.execute(text(
                "ALTER TABLE rendez_vous ADD COLUMN medecin_id INTEGER REFERENCES users(id)"
            ))


def init_db():
    app = create_app()
    with app.app_context():
        db.create_all()
        _ensure_rdv_columns()

        # Create roles
        for role_name in ('admin', 'medecin', 'secretaire'):
            if not Role.query.filter_by(name=role_name).first():
                db.session.add(Role(name=role_name))
        db.session.commit()

        # Create permissions
        for role_name, resource, action in PERMISSIONS:
            role = Role.query.filter_by(name=role_name).first()
            if not Permission.query.filter_by(
                role_id=role.id, resource=resource, action=action
            ).first():
                db.session.add(Permission(role_id=role.id, resource=resource, action=action))
        db.session.commit()

        # Create default admin user
        if not User.query.filter_by(username='admin').first():
            admin_role = Role.query.filter_by(name='admin').first()
            password_hash = bcrypt.hashpw(b'admin123', bcrypt.gensalt()).decode('utf-8')
            admin = User(
                username='admin',
                password_hash=password_hash,
                full_name='Administrateur',
                role_id=admin_role.id
            )
            db.session.add(admin)
            db.session.commit()
            print('✅ Base de données initialisée.')
            print('👤 Compte admin créé : username=admin, password=admin123')
        else:
            print('✅ Base de données déjà initialisée.')


if __name__ == '__main__':
    init_db()

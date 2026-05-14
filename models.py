from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


class Role(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    users = db.relationship('User', backref='role', lazy=True)
    permissions = db.relationship('Permission', backref='role', lazy=True)

    def __repr__(self):
        return f'<Role {self.name}>'


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(150))
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    patients_created = db.relationship('Patient', backref='creator', lazy=True,
                                       foreign_keys='Patient.created_by')
    rdvs_created = db.relationship('RendezVous', backref='creator', lazy=True,
                                   foreign_keys='RendezVous.created_by')

    def __repr__(self):
        return f'<User {self.username}>'


class Patient(db.Model):
    __tablename__ = 'patients'
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100))
    date_naissance = db.Column(db.Date, nullable=False)
    sexe = db.Column(db.String(1))  # 'M' or 'F'
    telephone = db.Column(db.String(30))
    adresse = db.Column(db.String(200))
    ville = db.Column(db.String(100))
    statut = db.Column(db.String(20), default='actif')
    paiement = db.Column(db.String(20))
    serieux = db.Column(db.String(20))
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    rendez_vous = db.relationship('RendezVous', backref='patient', lazy=True,
                                  cascade='all, delete-orphan')

    @property
    def age(self):
        today = datetime.today().date()
        born = self.date_naissance
        age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        return age

    @property
    def age_months(self):
        """Age in completed months — useful for nourrisson (<24 mo) cohorts."""
        today = datetime.today().date()
        born = self.date_naissance
        months = (today.year - born.year) * 12 + (today.month - born.month)
        if today.day < born.day:
            months -= 1
        return max(months, 0)

    def __repr__(self):
        return f'<Patient {self.nom} {self.prenom}>'


class RendezVous(db.Model):
    __tablename__ = 'rendez_vous'
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False)
    date_rdv = db.Column(db.DateTime, nullable=False)
    motif = db.Column(db.String(200))
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    fulfilled = db.Column(db.Boolean, nullable=False, default=False)
    fulfilled_at = db.Column(db.DateTime)
    cancelled = db.Column(db.Boolean, nullable=False, default=False)
    cancelled_at = db.Column(db.DateTime)
    medecin_id = db.Column(db.Integer, db.ForeignKey('users.id'))

    medecin = db.relationship('User', foreign_keys=[medecin_id])

    def __repr__(self):
        return f'<RendezVous {self.patient_id} {self.date_rdv}>'


class Permission(db.Model):
    __tablename__ = 'permissions'
    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)
    resource = db.Column(db.String(50), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    __table_args__ = (db.UniqueConstraint('role_id', 'resource', 'action'),)

    def __repr__(self):
        return f'<Permission {self.role_id} {self.resource} {self.action}>'

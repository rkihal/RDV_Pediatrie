"""Seed the database with realistic test data.

Idempotent: re-running keeps existing rows and adds only what's missing.
Run inside the app container:

    docker compose exec app python seed_data.py

Populates:
  - 3 médecins, 2 secrétaires (default password: changeme)
  - ~80 patients (pediatric age distribution, mix of statut/paiement/sérieux)
  - ~350 RDVs over the last 6 months + some upcoming, distributed unevenly
    across médecins so the performance report shows real differences
  - Patient/RDV mix tuned so each report finds something:
      * Rappel vaccinal: nourrissons <24mo without recent vaccin RDV
      * Perdus de vue: patients with last fulfilled RDV >12mo ago
      * Performance: uneven volumes + varied fulfilled/cancelled/no-show
"""
import random
import sys
from datetime import date, datetime, timedelta

import bcrypt

from app import create_app
from models import db, Role, User, Patient, RendezVous


# Determinism — same data every run unless tweaked.
SEED = 42

# ── Users ──────────────────────────────────────────────────────────────────────
DEFAULT_PASSWORD = 'changeme'

MEDECINS = [
    ('l.mendjel',  'Dr Lamis Mendjel'),
    ('h.brama',    'Dr Hassiba Brama'),
    ('m.alagi',    'Dr Mazein ALAGI'),
]
SECRETAIRES = [
    ('f.idrissi',   'Fatima Idrissi'),
    ('n.cherkaoui', 'Nadia Cherkaoui'),
]

# ── Patient name pool ──────────────────────────────────────────────────────────
NOMS = [
    'Amrani', 'Bennani', 'Tazi', 'Idrissi', 'Cherkaoui', 'Alaoui', 'Benjelloun',
    'Fassi', 'Bouhlal', 'Berrada', 'Kabbaj', 'Lahlou', 'Sefrioui', 'Chraibi',
    'Mernissi', 'Sqalli', 'Ouazzani', 'Bouazza', 'Hajji', 'Naciri', 'Filali',
    'Dupont', 'Martin', 'Bernard', 'Petit', 'Moreau', 'Laurent', 'Garcia',
]
PRENOMS_M = ['Yassir', 'Adam', 'Mehdi', 'Anas', 'Ilyas', 'Rayan', 'Amine',
             'Walid', 'Hamza', 'Oussama', 'Ayoub', 'Lucas', 'Hugo', 'Nathan',
             'Léo', 'Gabriel', 'Sami', 'Karim', 'Youssef', 'Reda', 'Imran',
             'Bilal', 'Adnan']
PRENOMS_F = ['Aïcha', 'Lina', 'Sara', 'Yasmine', 'Salma', 'Hiba', 'Imane',
             'Maryam', 'Nour', 'Inès', 'Camille', 'Manon', 'Léa', 'Chloé',
             'Emma', 'Rim', 'Douae', 'Malak', 'Soukaina', 'Rania', 'Aya']

VILLES = ['Casablanca', 'Rabat', 'Marrakech', 'Tanger', 'Fès', 'Agadir',
          'Salé', 'Mohammedia', 'Kénitra', 'Tétouan']

# Motifs grouped by canonical bucket. Probabilities are tuned per age band.
MOTIFS_VACCIN = ['Vaccin pentavalent', 'Vaccin ROR', 'Rappel DTP', 'Vaccin BCG',
                 'Vaccin Prevenar', 'Rappel hexavalent']
MOTIFS_SUIVI  = ['Suivi nourrisson', 'Contrôle 9 mois', 'Visite bien-portant',
                 'Suivi croissance']
MOTIFS_AIGU   = ['Fièvre', 'Otite', 'Angine', 'Bronchiolite', 'Gastro-entérite',
                 'Rhino-pharyngite', 'Toux persistante']
MOTIFS_CONSULT = ['Consultation', 'Consultation générale']
MOTIFS_CERTIF  = ['Certificat médical', 'Certificat sport']


def _ensure_user(rng, username, full_name, role_name):
    if User.query.filter_by(username=username).first():
        return
    role = Role.query.filter_by(name=role_name).first()
    if not role:
        raise RuntimeError(f'Role {role_name!r} missing — run init_db.py first.')
    pwd = bcrypt.hashpw(DEFAULT_PASSWORD.encode(), bcrypt.gensalt()).decode()
    db.session.add(User(
        username=username, full_name=full_name,
        password_hash=pwd, role_id=role.id,
    ))


def seed_users(rng):
    for u, name in MEDECINS:
        _ensure_user(rng, u, name, 'medecin')
    for u, name in SECRETAIRES:
        _ensure_user(rng, u, name, 'secretaire')
    db.session.commit()


# ── Patients ───────────────────────────────────────────────────────────────────
def _random_birthdate(rng):
    """Pediatric-skewed birthdate distribution.
    30% <2y, 30% 2-6y, 25% 6-12y, 15% 12-16y."""
    today = date.today()
    bucket = rng.random()
    if bucket < 0.30:
        days = rng.randint(30, 365 * 2)
    elif bucket < 0.60:
        days = rng.randint(365 * 2, 365 * 6)
    elif bucket < 0.85:
        days = rng.randint(365 * 6, 365 * 12)
    else:
        days = rng.randint(365 * 12, 365 * 16)
    return today - timedelta(days=days)


def _weighted(rng, options):
    """options = [(value, weight), ...]"""
    total = sum(w for _, w in options)
    r = rng.uniform(0, total)
    acc = 0
    for v, w in options:
        acc += w
        if r <= acc:
            return v
    return options[-1][0]


def seed_patients(rng, target=80, secretary_id=None):
    """Create patients up to `target` (idempotent on (nom, prenom, dob))."""
    existing = {(p.nom.lower(), (p.prenom or '').lower(), p.date_naissance)
                for p in Patient.query.all()}
    created = 0
    attempts = 0
    while Patient.query.count() < target and attempts < target * 5:
        attempts += 1
        sexe = rng.choice(['M', 'F'])
        prenom = rng.choice(PRENOMS_M if sexe == 'M' else PRENOMS_F)
        nom = rng.choice(NOMS)
        dob = _random_birthdate(rng)
        if (nom.lower(), prenom.lower(), dob) in existing:
            continue
        existing.add((nom.lower(), prenom.lower(), dob))

        phone = '0' + str(rng.randint(600000000, 799999999))
        ville = rng.choice(VILLES)
        statut = _weighted(rng, [('actif', 85), ('en attente', 10), ('blacklisté', 5)])
        paiement = _weighted(rng, [('payé', 80), ('impayé', 15), (None, 5)])
        serieux = _weighted(rng, [('sérieux', 70), (None, 20), ('non sérieux', 10)])

        db.session.add(Patient(
            nom=nom, prenom=prenom, date_naissance=dob, sexe=sexe,
            telephone=phone, ville=ville, adresse=f'{rng.randint(1, 200)} rue {rng.choice(NOMS)}',
            statut=statut, paiement=paiement, serieux=serieux,
            created_by=secretary_id,
        ))
        created += 1
        if created % 20 == 0:
            db.session.commit()
    db.session.commit()
    return created


# ── RDVs ───────────────────────────────────────────────────────────────────────
def _pick_motif(rng, age_months):
    """Age-aware motif distribution.
    <24mo: heavy on vaccin + suivi.
    2-6y: mix, vaccin still present.
    6+: mostly consultation/aigu/certif."""
    if age_months < 24:
        bucket = _weighted(rng, [('vaccin', 45), ('suivi', 30), ('aigu', 20), ('consult', 5)])
    elif age_months < 72:
        bucket = _weighted(rng, [('vaccin', 15), ('suivi', 20), ('aigu', 40), ('consult', 20), ('certif', 5)])
    else:
        bucket = _weighted(rng, [('vaccin', 5), ('suivi', 10), ('aigu', 45), ('consult', 30), ('certif', 10)])
    pool = {
        'vaccin':  MOTIFS_VACCIN,
        'suivi':   MOTIFS_SUIVI,
        'aigu':    MOTIFS_AIGU,
        'consult': MOTIFS_CONSULT,
        'certif':  MOTIFS_CERTIF,
    }[bucket]
    return rng.choice(pool)


def seed_rdvs(rng, target=350):
    if RendezVous.query.count() >= target:
        return 0

    # Look up our seeded médecins by username so order in the DB doesn't shift
    # weights to pre-existing test users.
    seeded_medecins = [User.query.filter_by(username=u).first() for u, _ in MEDECINS]
    seeded_medecins = [m for m in seeded_medecins if m is not None]
    if len(seeded_medecins) < 3:
        raise RuntimeError('Seeded médecins missing — run user seed first.')

    secretaires = [User.query.filter_by(username=u).first() for u, _ in SECRETAIRES]
    secretaires = [s for s in secretaires if s is not None]
    creators = secretaires or seeded_medecins

    patients = Patient.query.all()
    if not patients:
        raise RuntimeError('No patients — seed patients first.')

    # Uneven médecin workload to make the performance report meaningful.
    medecin_weights = [
        (seeded_medecins[0], 45),
        (seeded_medecins[1], 35),
        (seeded_medecins[2], 20),
    ]

    now = datetime.now()
    horizon_past = now - timedelta(days=210)  # ~7 months back
    horizon_future = now + timedelta(days=14)

    # Mark a couple of patients as "perdus de vue" — give them only a single
    # fulfilled RDV 14+ months ago, then nothing.
    perdus_count = max(5, len(patients) // 12)
    perdus_ids = {p.id for p in rng.sample(patients, k=perdus_count)}

    # Mark some nourrissons (<24mo) to skip vaccin RDVs so they appear in the
    # rappel vaccinal report. About 40% of nourrissons get NO vaccin RDV in 90d.
    nourrisson_ids = {p.id for p in patients if p.age_months < 24}
    skip_vaccin_ids = set(rng.sample(list(nourrisson_ids),
                                     k=max(1, int(len(nourrisson_ids) * 0.4))))

    created = 0
    target -= RendezVous.query.count()
    safety = target * 4
    while created < target and safety > 0:
        safety -= 1
        patient = rng.choice(patients)
        medecin = _weighted(rng, medecin_weights)

        if patient.id in perdus_ids:
            # Single old fulfilled RDV; skip the rest.
            existing = RendezVous.query.filter_by(patient_id=patient.id).count()
            if existing > 0:
                continue
            offset_days = rng.randint(380, 540)
            dt = now - timedelta(days=offset_days, hours=rng.randint(8, 17))
            motif = _pick_motif(rng, patient.age_months)
            rdv = RendezVous(
                patient_id=patient.id, medecin_id=medecin.id,
                date_rdv=dt, motif=motif, notes='',
                fulfilled=True, fulfilled_at=dt + timedelta(hours=1),
                created_by=rng.choice(creators).id,
            )
            db.session.add(rdv)
            created += 1
            continue

        # Build a date in the [horizon_past, horizon_future] range.
        days_offset = rng.randint(int((horizon_past - now).total_seconds() // 86400),
                                  int((horizon_future - now).total_seconds() // 86400))
        hour = rng.randint(8, 18)
        minute = rng.choice([0, 15, 30, 45])
        dt = (now + timedelta(days=days_offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)

        motif = _pick_motif(rng, patient.age_months)
        # If this patient is in skip_vaccin_ids and motif is vaccin → reroll non-vaccin.
        if patient.id in skip_vaccin_ids and motif in MOTIFS_VACCIN:
            motif = rng.choice(MOTIFS_AIGU + MOTIFS_CONSULT)

        # Status distribution depends on whether RDV is past or future.
        fulfilled = False
        cancelled = False
        fulfilled_at = None
        cancelled_at = None
        if dt < now:
            r = rng.random()
            if r < 0.72:
                fulfilled = True
                fulfilled_at = dt + timedelta(minutes=rng.randint(10, 90))
            elif r < 0.85:
                cancelled = True
                cancelled_at = dt - timedelta(hours=rng.randint(1, 48))
            # else: no-show (not fulfilled, not cancelled)
        else:
            # Future RDV — small chance of pre-cancellation.
            if rng.random() < 0.05:
                cancelled = True
                cancelled_at = now - timedelta(hours=rng.randint(1, 24))

        notes = rng.choice(['', '', '', 'À rappeler la veille.', 'Apporter carnet de santé.'])
        rdv = RendezVous(
            patient_id=patient.id, medecin_id=medecin.id,
            date_rdv=dt, motif=motif, notes=notes,
            fulfilled=fulfilled, fulfilled_at=fulfilled_at,
            cancelled=cancelled, cancelled_at=cancelled_at,
            created_by=rng.choice(creators).id,
        )
        db.session.add(rdv)
        created += 1
        if created % 50 == 0:
            db.session.commit()

    db.session.commit()
    return created


# ── Main ───────────────────────────────────────────────────────────────────────
def reset_seeded_data():
    """Wipe RDVs and patients; keep users. Use before re-seeding."""
    n_rdv = RendezVous.query.delete()
    n_pat = Patient.query.delete()
    db.session.commit()
    print(f'   wiped {n_rdv} RDVs and {n_pat} patients (users kept)')


def run():
    rng = random.Random(SEED)
    app = create_app()
    with app.app_context():
        if '--reset' in sys.argv:
            print('▶  Resetting seeded data…')
            reset_seeded_data()
        print('▶  Seeding users…')
        seed_users(rng)

        # Pick a secretary to credit patient creations to.
        sec = User.query.join(Role).filter(Role.name == 'secretaire').first()
        sec_id = sec.id if sec else None

        print('▶  Seeding patients…')
        n_patients = seed_patients(rng, target=80, secretary_id=sec_id)
        print(f'   created {n_patients} new patients '
              f'(total: {Patient.query.count()})')

        print('▶  Seeding RDVs…')
        n_rdvs = seed_rdvs(rng, target=350)
        print(f'   created {n_rdvs} new RDVs '
              f'(total: {RendezVous.query.count()})')

        print()
        print('✅  Done.')
        print(f'   Médecins:    {", ".join(u for u, _ in MEDECINS)} (password: {DEFAULT_PASSWORD})')
        print(f'   Secrétaires: {", ".join(u for u, _ in SECRETAIRES)} (password: {DEFAULT_PASSWORD})')


if __name__ == '__main__':
    run()

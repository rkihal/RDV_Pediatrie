import csv
import io
from datetime import date, datetime, timedelta

from urllib.parse import urlparse

from flask import (Blueprint, abort, flash, jsonify, redirect,
                   render_template, request, url_for, Response)
from flask_login import login_required, current_user
import bcrypt

from models import db, Patient, RendezVous, User, Role
from rbac import has_permission, require_permission, require_role
import motif as motif_lib

main_bp = Blueprint('main', __name__)


def _back(default_endpoint):
    """Redirect to the referring page if same-host, else to a default endpoint."""
    ref = request.referrer
    if ref:
        ref_host = urlparse(ref).netloc
        if ref_host == request.host:
            return redirect(ref)
    return redirect(url_for(default_endpoint))


def _perm_flags():
    """Common permission flags used across pages."""
    return {
        'can_edit_patients': has_permission('patients', 'write'),
        'can_delete_patients': has_permission('patients', 'delete'),
        'can_view_paiement': has_permission('billing', 'read'),
        'can_edit_paiement': has_permission('billing', 'write'),
        'can_manage_rdv': has_permission('rdv', 'write'),
    }


def _is_medecin():
    return current_user.is_authenticated and current_user.role.name == 'medecin'


def _visible_rdv_query():
    """Base RDV query scoped to what the current user is allowed to see.
    A médecin only sees RDVs assigned to them; admin and secrétaire see all."""
    q = RendezVous.query
    if _is_medecin():
        q = q.filter(RendezVous.medecin_id == current_user.id)
    return q


def _medecins():
    """Active médecin users, ordered by display name."""
    return (User.query
            .join(Role)
            .filter(Role.name == 'medecin')
            .order_by(User.full_name.asc(), User.username.asc())
            .all())


# A RDV is considered "no-show" if its scheduled time is past, it was never
# marked fulfilled, and it was never cancelled. We add a 1-hour grace period so
# late arrivals aren't counted while the visit is still in progress.
NOSHOW_GRACE_HOURS = 1


def _is_noshow_filter():
    """SQLAlchemy filter clause for the no-show definition."""
    cutoff = datetime.now() - timedelta(hours=NOSHOW_GRACE_HOURS)
    return db.and_(
        RendezVous.fulfilled.is_(False),
        RendezVous.cancelled.is_(False),
        RendezVous.date_rdv < cutoff,
    )


# ── Dashboard ──────────────────────────────────────────────────────────────────

@main_bp.route('/')
@login_required
def dashboard():
    today = date.today()

    total_patients = Patient.query.count()
    blacklisted = Patient.query.filter_by(statut='blacklisté').count()
    unpaid = Patient.query.filter_by(paiement='impayé').count()
    non_serieux = Patient.query.filter_by(serieux='non sérieux').count()

    today_q = _visible_rdv_query().filter(db.func.date(RendezVous.date_rdv) == today)

    rdv_today = today_q.filter(RendezVous.cancelled.is_(False)).count()
    rdv_today_fulfilled = today_q.filter(RendezVous.fulfilled.is_(True)).count()
    rdv_today_cancelled = today_q.filter(RendezVous.cancelled.is_(True)).count()
    rdv_today_noshow = today_q.filter(_is_noshow_filter()).count()

    rdvs_today = (
        today_q.join(Patient)
               .order_by(RendezVous.date_rdv)
               .all()
    )

    # 14-day trend (today − 13 → today), excluding cancelled.
    trend_from = today - timedelta(days=13)
    trend_rows = (
        _visible_rdv_query()
        .with_entities(
            db.func.date(RendezVous.date_rdv).label('d'),
            db.func.count(RendezVous.id).label('n'),
        )
        .filter(
            db.func.date(RendezVous.date_rdv) >= trend_from,
            db.func.date(RendezVous.date_rdv) <= today,
            RendezVous.cancelled.is_(False),
        )
        .group_by(db.func.date(RendezVous.date_rdv))
        .all()
    )
    counts_by_day = {r.d: int(r.n) for r in trend_rows}
    trend_labels = []
    trend_values = []
    cur = trend_from
    while cur <= today:
        trend_labels.append(cur.isoformat())
        trend_values.append(counts_by_day.get(cur, 0))
        cur += timedelta(days=1)
    trend_chart = {'labels': trend_labels, 'data': trend_values}

    return render_template(
        'dashboard.html',
        rdvs_today=rdvs_today,
        total_patients=total_patients,
        rdv_today=rdv_today,
        rdv_today_fulfilled=rdv_today_fulfilled,
        rdv_today_cancelled=rdv_today_cancelled,
        rdv_today_noshow=rdv_today_noshow,
        blacklisted=blacklisted,
        unpaid=unpaid,
        non_serieux=non_serieux,
        today=today,
        trend_chart=trend_chart,
        medecins=_medecins(),
        is_medecin_user=_is_medecin(),
        **_perm_flags(),
    )


# ── Patients page ──────────────────────────────────────────────────────────────

@main_bp.route('/patients')
@login_required
@require_permission('patients', 'read')
def patients_list():
    q_nom = request.args.get('nom', '').strip()
    q_age_min = request.args.get('age_min', '').strip()
    q_age_max = request.args.get('age_max', '').strip()
    q_statut = request.args.get('statut', '').strip()
    q_paiement = request.args.get('paiement', '').strip()
    q_serieux = request.args.get('serieux', '').strip()
    q_ville = request.args.get('ville', '').strip()
    q_date_rdv = request.args.get('date_rdv', '').strip()

    query = Patient.query
    if q_nom:
        like = f'%{q_nom}%'
        query = query.filter(
            db.or_(Patient.nom.ilike(like), Patient.prenom.ilike(like))
        )
    if q_statut:
        query = query.filter_by(statut=q_statut)
    if q_paiement:
        query = query.filter_by(paiement=q_paiement)
    if q_serieux:
        query = query.filter_by(serieux=q_serieux)
    if q_ville:
        query = query.filter(Patient.ville.ilike(f'%{q_ville}%'))

    patients = query.order_by(Patient.nom).all()

    if q_age_min:
        try:
            patients = [p for p in patients if p.age >= int(q_age_min)]
        except ValueError:
            pass
    if q_age_max:
        try:
            patients = [p for p in patients if p.age <= int(q_age_max)]
        except ValueError:
            pass

    if q_date_rdv:
        try:
            rdv_date = datetime.strptime(q_date_rdv, '%Y-%m-%d').date()
            ids_with_rdv = {
                r.patient_id for r in RendezVous.query.filter(
                    db.func.date(RendezVous.date_rdv) == rdv_date
                ).all()
            }
            patients = [p for p in patients if p.id in ids_with_rdv]
        except ValueError:
            pass

    return render_template(
        'patients.html',
        patients=patients,
        filters={
            'nom': q_nom, 'age_min': q_age_min, 'age_max': q_age_max,
            'statut': q_statut, 'paiement': q_paiement, 'serieux': q_serieux,
            'ville': q_ville, 'date_rdv': q_date_rdv,
        },
        medecins=_medecins(),
        is_medecin_user=_is_medecin(),
        **_perm_flags(),
    )


# ── RDV page ───────────────────────────────────────────────────────────────────

@main_bp.route('/rdv')
@login_required
@require_permission('rdv', 'read')
def rdv_list():
    q_patient_id = request.args.get('patient_id', '').strip()
    q_date_from = request.args.get('date_from', '').strip()
    q_date_to = request.args.get('date_to', '').strip()
    q_status = request.args.get('status', '').strip()  # '', 'upcoming', 'fulfilled', 'cancelled'

    query = _visible_rdv_query().join(Patient)

    selected_patient = None
    if q_patient_id:
        try:
            pid = int(q_patient_id)
            selected_patient = Patient.query.get(pid)
            if selected_patient:
                query = query.filter(RendezVous.patient_id == pid)
        except ValueError:
            pass

    if q_date_from:
        try:
            d = datetime.strptime(q_date_from, '%Y-%m-%d').date()
            query = query.filter(db.func.date(RendezVous.date_rdv) >= d)
        except ValueError:
            pass
    if q_date_to:
        try:
            d = datetime.strptime(q_date_to, '%Y-%m-%d').date()
            query = query.filter(db.func.date(RendezVous.date_rdv) <= d)
        except ValueError:
            pass

    if q_status == 'upcoming':
        query = query.filter(
            RendezVous.fulfilled.is_(False),
            RendezVous.cancelled.is_(False),
            RendezVous.date_rdv >= datetime.now(),
        )
    elif q_status == 'fulfilled':
        query = query.filter(RendezVous.fulfilled.is_(True))
    elif q_status == 'cancelled':
        query = query.filter(RendezVous.cancelled.is_(True))

    rdvs = query.order_by(RendezVous.date_rdv.desc()).all()

    return render_template(
        'rdv.html',
        rdvs=rdvs,
        selected_patient=selected_patient,
        filters={
            'patient_id': q_patient_id,
            'date_from': q_date_from,
            'date_to': q_date_to,
            'status': q_status,
        },
        medecins=_medecins(),
        is_medecin_user=_is_medecin(),
        **_perm_flags(),
    )


# ── Patients ───────────────────────────────────────────────────────────────────

@main_bp.route('/patients/add', methods=['POST'])
@login_required
@require_permission('patients', 'write')
def add_patient():
    nom = request.form.get('nom', '').strip()
    prenom = request.form.get('prenom', '').strip()
    date_naissance_str = request.form.get('date_naissance', '').strip()
    sexe = request.form.get('sexe', '').strip()
    telephone = request.form.get('telephone', '').strip()
    adresse = request.form.get('adresse', '').strip()
    ville = request.form.get('ville', '').strip()
    statut = request.form.get('statut', 'actif').strip()
    paiement = request.form.get('paiement', '').strip() or None
    serieux = request.form.get('serieux', '').strip() or None

    if not nom or not date_naissance_str:
        flash('Nom et date de naissance sont obligatoires.', 'danger')
        return _back('main.patients_list')

    try:
        date_naissance = datetime.strptime(date_naissance_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Format de date invalide.', 'danger')
        return _back('main.patients_list')

    patient = Patient(
        nom=nom, prenom=prenom, date_naissance=date_naissance,
        sexe=sexe, telephone=telephone, adresse=adresse, ville=ville,
        statut=statut, paiement=paiement, serieux=serieux,
        created_by=current_user.id
    )
    db.session.add(patient)
    db.session.commit()
    flash(f'Patient {nom} {prenom} ajouté avec succès.', 'success')
    return _back('main.patients_list')


@main_bp.route('/patients/<int:patient_id>/edit', methods=['POST'])
@login_required
@require_permission('patients', 'write')
def edit_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)

    patient.nom = request.form.get('nom', patient.nom).strip()
    patient.prenom = request.form.get('prenom', patient.prenom or '').strip()
    date_naissance_str = request.form.get('date_naissance', '').strip()
    if date_naissance_str:
        try:
            patient.date_naissance = datetime.strptime(date_naissance_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Format de date invalide.', 'danger')
            return _back('main.patients_list')

    patient.sexe = request.form.get('sexe', patient.sexe or '').strip()
    patient.telephone = request.form.get('telephone', patient.telephone or '').strip()
    patient.adresse = request.form.get('adresse', patient.adresse or '').strip()
    patient.ville = request.form.get('ville', patient.ville or '').strip()
    patient.statut = request.form.get('statut', patient.statut).strip()

    new_paiement = request.form.get('paiement', '').strip()
    new_serieux = request.form.get('serieux', '').strip()

    if has_permission('billing', 'write'):
        patient.paiement = new_paiement or None

    patient.serieux = new_serieux or None

    db.session.commit()
    flash('Patient mis à jour avec succès.', 'success')
    return _back('main.patients_list')


@main_bp.route('/patients/<int:patient_id>/delete', methods=['POST'])
@login_required
@require_permission('patients', 'delete')
def delete_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    db.session.delete(patient)
    db.session.commit()
    flash('Patient supprimé.', 'success')
    return _back('main.patients_list')


@main_bp.route('/patients/search')
@login_required
@require_permission('patients', 'read')
def search_patients():
    q = request.args.get('q', '', type=str).strip()
    query = Patient.query
    if q:
        like = f'%{q}%'
        query = query.filter(
            db.or_(
                Patient.nom.ilike(like),
                Patient.prenom.ilike(like),
                Patient.telephone.ilike(like),
            )
        )
    results = (query.order_by(Patient.nom.asc(), Patient.prenom.asc())
                    .limit(10).all())
    return jsonify([
        {
            'id': p.id,
            'nom': p.nom,
            'prenom': p.prenom or '',
            'telephone': p.telephone or '',
        }
        for p in results
    ])


@main_bp.route('/patients/<int:patient_id>/json')
@login_required
@require_permission('patients', 'read')
def get_patient_json(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    return jsonify({
        'id': patient.id,
        'nom': patient.nom,
        'prenom': patient.prenom,
        'date_naissance': patient.date_naissance.strftime('%Y-%m-%d'),
        'sexe': patient.sexe,
        'telephone': patient.telephone,
        'adresse': patient.adresse,
        'ville': patient.ville,
        'statut': patient.statut,
        'paiement': patient.paiement,
        'serieux': patient.serieux,
    })


# ── Rendez-vous ────────────────────────────────────────────────────────────────

@main_bp.route('/rdv/add', methods=['POST'])
@login_required
@require_permission('rdv', 'write')
def add_rdv():
    patient_id = request.form.get('patient_id')
    date_rdv_str = request.form.get('date_rdv', '').strip()
    motif = request.form.get('motif', '').strip()
    notes = request.form.get('notes', '').strip()
    medecin_id_raw = request.form.get('medecin_id', '').strip()

    if not patient_id or not date_rdv_str:
        flash('Patient et date/heure sont obligatoires.', 'danger')
        return _back('main.rdv_list')

    try:
        date_rdv = datetime.strptime(date_rdv_str, '%Y-%m-%dT%H:%M')
    except ValueError:
        flash('Format de date/heure invalide.', 'danger')
        return _back('main.rdv_list')

    # Resolve the médecin the RDV is for.
    if _is_medecin():
        medecin_id = current_user.id
    else:
        if not medecin_id_raw:
            flash('Veuillez sélectionner un médecin.', 'danger')
            return _back('main.rdv_list')
        try:
            medecin_id = int(medecin_id_raw)
        except ValueError:
            flash('Médecin invalide.', 'danger')
            return _back('main.rdv_list')
        # Verify the target user is actually a médecin.
        target = User.query.get(medecin_id)
        if not target or not target.role or target.role.name != 'medecin':
            flash('Médecin invalide.', 'danger')
            return _back('main.rdv_list')

    rdv = RendezVous(
        patient_id=int(patient_id),
        date_rdv=date_rdv,
        motif=motif,
        notes=notes,
        created_by=current_user.id,
        medecin_id=medecin_id,
    )
    db.session.add(rdv)
    db.session.commit()
    flash('Rendez-vous ajouté avec succès.', 'success')
    return _back('main.rdv_list')


@main_bp.route('/rdv/<int:rdv_id>/fulfill', methods=['POST'])
@login_required
@require_permission('rdv', 'write')
def toggle_rdv_fulfilled(rdv_id):
    rdv = RendezVous.query.get_or_404(rdv_id)
    if _is_medecin() and rdv.medecin_id != current_user.id:
        abort(403)
    if rdv.fulfilled:
        rdv.fulfilled = False
        rdv.fulfilled_at = None
        flash('Rendez-vous marqué comme non honoré.', 'info')
    else:
        rdv.fulfilled = True
        rdv.fulfilled_at = datetime.utcnow()
        rdv.cancelled = False
        rdv.cancelled_at = None
        flash('Rendez-vous marqué comme honoré.', 'success')
    db.session.commit()
    return _back('main.rdv_list')


@main_bp.route('/rdv/<int:rdv_id>/cancel', methods=['POST'])
@login_required
@require_permission('rdv', 'write')
def toggle_rdv_cancelled(rdv_id):
    rdv = RendezVous.query.get_or_404(rdv_id)
    if _is_medecin() and rdv.medecin_id != current_user.id:
        abort(403)
    if rdv.cancelled:
        rdv.cancelled = False
        rdv.cancelled_at = None
        flash('Annulation retirée.', 'info')
    else:
        rdv.cancelled = True
        rdv.cancelled_at = datetime.utcnow()
        rdv.fulfilled = False
        rdv.fulfilled_at = None
        flash('Rendez-vous annulé.', 'success')
    db.session.commit()
    return _back('main.rdv_list')


# ── Reports ────────────────────────────────────────────────────────────────────

@main_bp.route('/rapports')
@login_required
@require_permission('patients', 'read')
def rapports_index():
    return render_template('rapports/index.html', **_perm_flags())


# Period helper for performance reports.
PERIOD_LABELS = [
    ('this_month',  'Ce mois'),
    ('last_month',  'Mois dernier'),
    ('last_90',     '90 derniers jours'),
    ('this_year',   'Cette année'),
    ('custom',      'Personnalisé'),
]


def _resolve_period(name, date_from_str='', date_to_str=''):
    """Return (date_from, date_to, label) for a named or custom period."""
    today = date.today()
    if name == 'last_month':
        first_this_month = today.replace(day=1)
        last_prev = first_this_month - timedelta(days=1)
        d_from = last_prev.replace(day=1)
        d_to = last_prev
    elif name == 'last_90':
        d_from = today - timedelta(days=90)
        d_to = today
    elif name == 'this_year':
        d_from = today.replace(month=1, day=1)
        d_to = today
    elif name == 'custom':
        try:
            d_from = datetime.strptime(date_from_str, '%Y-%m-%d').date()
        except ValueError:
            d_from = today.replace(day=1)
        try:
            d_to = datetime.strptime(date_to_str, '%Y-%m-%d').date()
        except ValueError:
            d_to = today
        if d_to < d_from:
            d_from, d_to = d_to, d_from
    else:  # this_month (default)
        name = 'this_month'
        d_from = today.replace(day=1)
        d_to = today
    label = dict(PERIOD_LABELS).get(name, '')
    return d_from, d_to, name, label


def _performance_rows(d_from, d_to):
    """Aggregate RDV stats per médecin over the closed date range [d_from, d_to]."""
    base = (db.session.query(
                User.id.label('medecin_id'),
                User.full_name.label('full_name'),
                User.username.label('username'),
                db.func.count(RendezVous.id).label('total'),
                db.func.sum(db.case((RendezVous.fulfilled.is_(True),  1), else_=0)).label('fulfilled'),
                db.func.sum(db.case((RendezVous.cancelled.is_(True),  1), else_=0)).label('cancelled'),
                db.func.sum(db.case((db.and_(
                    RendezVous.fulfilled.is_(False),
                    RendezVous.cancelled.is_(False),
                    RendezVous.date_rdv < (datetime.now() - timedelta(hours=NOSHOW_GRACE_HOURS)),
                ), 1), else_=0)).label('noshow'),
                db.func.count(db.distinct(RendezVous.patient_id)).label('unique_patients'),
            )
            .select_from(User)
            .join(Role, User.role_id == Role.id)
            .outerjoin(RendezVous, db.and_(
                RendezVous.medecin_id == User.id,
                db.func.date(RendezVous.date_rdv) >= d_from,
                db.func.date(RendezVous.date_rdv) <= d_to,
            ))
            .filter(Role.name == 'medecin'))

    if _is_medecin():
        base = base.filter(User.id == current_user.id)

    base = base.group_by(User.id, User.full_name, User.username).order_by(db.desc('total'))
    rows = []
    for r in base.all():
        total = int(r.total or 0)
        fulfilled = int(r.fulfilled or 0)
        cancelled = int(r.cancelled or 0)
        noshow = int(r.noshow or 0)
        # Présence = honored / (total - cancelled). Denominator excludes cancelled
        # because those are no-faults; no-shows stay in the denominator.
        denom = total - cancelled
        presence_rate = (fulfilled / denom * 100) if denom > 0 else None
        rows.append({
            'medecin_id': r.medecin_id,
            'display_name': r.full_name or r.username,
            'total': total,
            'fulfilled': fulfilled,
            'cancelled': cancelled,
            'noshow': noshow,
            'unique_patients': int(r.unique_patients or 0),
            'presence_rate': presence_rate,
        })
    return rows


def _performance_daily_series(d_from, d_to, medecin_rows):
    """Return per-day RDV counts per médecin over the period.

    Output: {'labels': [iso dates], 'series': {medecin_id: [counts]}}
    Cancelled RDVs are excluded so the line reflects real activity."""
    medecin_ids = [r['medecin_id'] for r in medecin_rows if r['total'] > 0]
    if not medecin_ids:
        return {'labels': [], 'series': {}}

    q = (db.session.query(
            db.func.date(RendezVous.date_rdv).label('d'),
            RendezVous.medecin_id.label('mid'),
            db.func.count(RendezVous.id).label('n'),
         )
         .filter(
             RendezVous.medecin_id.in_(medecin_ids),
             db.func.date(RendezVous.date_rdv) >= d_from,
             db.func.date(RendezVous.date_rdv) <= d_to,
             RendezVous.cancelled.is_(False),
         )
         .group_by(db.func.date(RendezVous.date_rdv), RendezVous.medecin_id))

    by_day = {}
    for row in q.all():
        by_day.setdefault(row.d, {})[row.mid] = int(row.n)

    days = []
    cur = d_from
    while cur <= d_to:
        days.append(cur)
        cur += timedelta(days=1)

    series = {mid: [by_day.get(day, {}).get(mid, 0) for day in days]
              for mid in medecin_ids}
    return {
        'labels': [d.isoformat() for d in days],
        'series': series,
    }


@main_bp.route('/rapports/performance-medecins')
@login_required
@require_permission('patients', 'read')
def rapport_performance_medecins():
    period = request.args.get('period', 'this_month')
    date_from_str = request.args.get('date_from', '')
    date_to_str = request.args.get('date_to', '')
    d_from, d_to, period, label = _resolve_period(period, date_from_str, date_to_str)
    rows = _performance_rows(d_from, d_to)

    totals = {
        'total':     sum(r['total']     for r in rows),
        'fulfilled': sum(r['fulfilled'] for r in rows),
        'cancelled': sum(r['cancelled'] for r in rows),
        'noshow':    sum(r['noshow']    for r in rows),
        'unique_patients': sum(r['unique_patients'] for r in rows),
    }
    denom = totals['total'] - totals['cancelled']
    totals['presence_rate'] = (totals['fulfilled'] / denom * 100) if denom > 0 else None

    # Chart datasets — built server-side so the template stays declarative.
    active_rows = [r for r in rows if r['total'] > 0]
    status_chart = {
        'labels':    [r['display_name'] for r in active_rows],
        'fulfilled': [r['fulfilled']    for r in active_rows],
        'cancelled': [r['cancelled']    for r in active_rows],
        'noshow':    [r['noshow']       for r in active_rows],
    }
    timeline = _performance_daily_series(d_from, d_to, rows)
    name_by_id = {r['medecin_id']: r['display_name'] for r in rows}
    timeline_chart = {
        'labels': timeline['labels'],
        'datasets': [
            {'mid': mid, 'name': name_by_id.get(mid, '—'), 'data': data}
            for mid, data in timeline['series'].items()
        ],
    }

    return render_template(
        'rapports/performance_medecins.html',
        rows=rows, totals=totals,
        period=period, period_label=label,
        period_labels=PERIOD_LABELS,
        d_from=d_from, d_to=d_to,
        date_from_str=date_from_str, date_to_str=date_to_str,
        status_chart=status_chart,
        timeline_chart=timeline_chart,
        **_perm_flags(),
    )


@main_bp.route('/rapports/performance-medecins.csv')
@login_required
@require_permission('patients', 'read')
def rapport_performance_medecins_csv():
    period = request.args.get('period', 'this_month')
    date_from_str = request.args.get('date_from', '')
    date_to_str = request.args.get('date_to', '')
    d_from, d_to, _, label = _resolve_period(period, date_from_str, date_to_str)
    rows = _performance_rows(d_from, d_to)

    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Période', f'{label} ({d_from:%d/%m/%Y} → {d_to:%d/%m/%Y})'])
    w.writerow([])
    w.writerow(['Médecin', 'RDV totaux', 'Honorés', 'Annulés', 'Absences',
                'Patients uniques', 'Taux de présence (%)'])
    for r in rows:
        w.writerow([
            r['display_name'], r['total'], r['fulfilled'], r['cancelled'],
            r['noshow'], r['unique_patients'],
            f"{r['presence_rate']:.1f}" if r['presence_rate'] is not None else '',
        ])
    return Response(
        out.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=performance_medecins_{d_from}_{d_to}.csv'},
    )


def _patient_query_scoped_to_user():
    """Patients visible to the current user. Médecin sees only patients with
    at least one RDV assigned to them; admin/secrétaire see all patients."""
    q = Patient.query
    if _is_medecin():
        patient_ids = (db.session.query(RendezVous.patient_id)
                       .filter(RendezVous.medecin_id == current_user.id)
                       .distinct())
        q = q.filter(Patient.id.in_(patient_ids))
    return q


def _rappel_vaccinal_rows():
    """Children <24 months, statut actif, with no 'Vaccin'-bucket RDV in the
    last 90 days. Ordered youngest-first (most urgent at top)."""
    cutoff_birth = datetime.now().date() - timedelta(days=365 * 2)
    recent_vaccin_cutoff = datetime.now() - timedelta(days=90)

    # Patients with at least one recent vaccin RDV — to exclude.
    recent_vaccin_patient_ids = (
        db.session.query(RendezVous.patient_id)
        .filter(
            motif_lib.motif_matches('Vaccin'),
            RendezVous.date_rdv >= recent_vaccin_cutoff,
            RendezVous.cancelled.is_(False),
        )
        .distinct()
    )

    q = (_patient_query_scoped_to_user()
         .filter(
             Patient.date_naissance >= cutoff_birth,
             Patient.statut == 'actif',
             ~Patient.id.in_(recent_vaccin_patient_ids),
         )
         .order_by(Patient.date_naissance.desc()))  # youngest first

    rows = []
    for p in q.all():
        last_vaccin = (
            RendezVous.query
            .filter(RendezVous.patient_id == p.id,
                    motif_lib.motif_matches('Vaccin'))
            .order_by(RendezVous.date_rdv.desc())
            .first()
        )
        rows.append({
            'patient': p,
            'age_months': p.age_months,
            'last_vaccin_at': last_vaccin.date_rdv if last_vaccin else None,
        })
    return rows


@main_bp.route('/rapports/rappel-vaccinal')
@login_required
@require_permission('patients', 'read')
def rapport_rappel_vaccinal():
    rows = _rappel_vaccinal_rows()
    return render_template('rapports/rappel_vaccinal.html', rows=rows, **_perm_flags())


@main_bp.route('/rapports/rappel-vaccinal.csv')
@login_required
@require_permission('patients', 'read')
def rapport_rappel_vaccinal_csv():
    rows = _rappel_vaccinal_rows()
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Nom', 'Prénom', 'Âge (mois)', 'Téléphone', 'Ville', 'Dernier RDV vaccin'])
    for r in rows:
        p = r['patient']
        w.writerow([
            p.nom, p.prenom or '', r['age_months'], p.telephone or '', p.ville or '',
            r['last_vaccin_at'].strftime('%d/%m/%Y') if r['last_vaccin_at'] else '',
        ])
    return Response(
        out.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=rappel_vaccinal.csv'},
    )


def _perdus_de_vue_rows(months: int):
    """Patients with no fulfilled RDV in the last `months` months, excluding
    blacklisted and patients still under 16 (still pediatric-relevant)."""
    cutoff = datetime.now() - timedelta(days=30 * months)
    birth_cutoff_pediatric = datetime.now().date() - timedelta(days=365 * 16)

    # Patients with a fulfilled RDV after cutoff — exclude.
    recent_visit_patient_ids = (
        db.session.query(RendezVous.patient_id)
        .filter(
            RendezVous.fulfilled.is_(True),
            RendezVous.date_rdv >= cutoff,
        )
        .distinct()
    )

    q = (_patient_query_scoped_to_user()
         .filter(
             Patient.statut != 'blacklisté',
             Patient.date_naissance > birth_cutoff_pediatric,
             ~Patient.id.in_(recent_visit_patient_ids),
         ))

    rows = []
    for p in q.all():
        last_rdv = (
            RendezVous.query
            .filter(RendezVous.patient_id == p.id, RendezVous.fulfilled.is_(True))
            .order_by(RendezVous.date_rdv.desc())
            .first()
        )
        rows.append({
            'patient': p,
            'last_rdv_at': last_rdv.date_rdv if last_rdv else None,
            'last_motif': last_rdv.motif if last_rdv else None,
        })
    # Sort by last_rdv_at asc (most lost first), patients with no RDV last.
    rows.sort(key=lambda r: (r['last_rdv_at'] is None, r['last_rdv_at'] or datetime.min))
    return rows


@main_bp.route('/rapports/patients-perdus-vue')
@login_required
@require_permission('patients', 'read')
def rapport_perdus_de_vue():
    try:
        months = int(request.args.get('months', '12'))
    except ValueError:
        months = 12
    months = max(1, min(months, 60))
    rows = _perdus_de_vue_rows(months)
    return render_template(
        'rapports/perdus_de_vue.html',
        rows=rows, months=months, **_perm_flags(),
    )


@main_bp.route('/rapports/patients-perdus-vue.csv')
@login_required
@require_permission('patients', 'read')
def rapport_perdus_de_vue_csv():
    try:
        months = int(request.args.get('months', '12'))
    except ValueError:
        months = 12
    months = max(1, min(months, 60))
    rows = _perdus_de_vue_rows(months)
    out = io.StringIO()
    w = csv.writer(out, delimiter=';')
    w.writerow(['Nom', 'Prénom', 'Âge', 'Téléphone', 'Ville', 'Dernier RDV', 'Dernier motif'])
    for r in rows:
        p = r['patient']
        w.writerow([
            p.nom, p.prenom or '', p.age, p.telephone or '', p.ville or '',
            r['last_rdv_at'].strftime('%d/%m/%Y') if r['last_rdv_at'] else 'Aucun',
            r['last_motif'] or '',
        ])
    return Response(
        out.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=patients_perdus_de_vue_{months}m.csv'},
    )


# ── Export CSV ─────────────────────────────────────────────────────────────────

@main_bp.route('/export/csv')
@login_required
@require_permission('patients', 'read')
def export_csv():
    patients = Patient.query.order_by(Patient.nom).all()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=';')

    headers = ['ID', 'Nom', 'Prénom', 'Date Naissance', 'Âge', 'Sexe',
               'Téléphone', 'Adresse', 'Ville', 'Statut', 'Paiement', 'Sérieux']
    writer.writerow(headers)

    for p in patients:
        row = [
            p.id, p.nom, p.prenom or '',
            p.date_naissance.strftime('%d/%m/%Y'),
            p.age, p.sexe or '', p.telephone or '',
            p.adresse or '', p.ville or '',
            p.statut, p.paiement or '', p.serieux or ''
        ]
        writer.writerow(row)

    output.seek(0)
    bom = '\ufeff'
    response = Response(
        bom + output.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={
            'Content-Disposition': f'attachment; filename=patients_{date.today()}.csv'
        }
    )
    return response


# ── Admin: User Management ─────────────────────────────────────────────────────

@main_bp.route('/admin/users')
@login_required
@require_role('admin')
def admin_users():
    users = User.query.order_by(User.username).all()
    roles = Role.query.all()
    return render_template('admin_users.html', users=users, roles=roles)


@main_bp.route('/admin/users/add', methods=['POST'])
@login_required
@require_role('admin')
def add_user():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    full_name = request.form.get('full_name', '').strip()
    role_id = request.form.get('role_id')

    if not username or not password or not role_id:
        flash('Tous les champs sont obligatoires.', 'danger')
        return redirect(url_for('main.admin_users'))

    if User.query.filter_by(username=username).first():
        flash('Ce nom d\'utilisateur existe déjà.', 'danger')
        return redirect(url_for('main.admin_users'))

    password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    user = User(username=username, password_hash=password_hash,
                full_name=full_name, role_id=int(role_id))
    db.session.add(user)
    db.session.commit()
    flash(f'Utilisateur {username} créé.', 'success')
    return redirect(url_for('main.admin_users'))


@main_bp.route('/admin/users/<int:user_id>/edit', methods=['POST'])
@login_required
@require_role('admin')
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    user.full_name = request.form.get('full_name', user.full_name or '').strip()
    role_id = request.form.get('role_id')
    if role_id:
        user.role_id = int(role_id)
    new_password = request.form.get('password', '').strip()
    if new_password:
        user.password_hash = bcrypt.hashpw(
            new_password.encode('utf-8'), bcrypt.gensalt()
        ).decode('utf-8')
    db.session.commit()
    flash('Utilisateur mis à jour.', 'success')
    return redirect(url_for('main.admin_users'))


@main_bp.route('/admin/users/<int:user_id>/delete', methods=['POST'])
@login_required
@require_role('admin')
def delete_user(user_id):
    if user_id == current_user.id:
        flash('Vous ne pouvez pas supprimer votre propre compte.', 'danger')
        return redirect(url_for('main.admin_users'))
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    flash('Utilisateur supprimé.', 'success')
    return redirect(url_for('main.admin_users'))


@main_bp.route('/admin/users/<int:user_id>/json')
@login_required
@require_role('admin')
def get_user_json(user_id):
    user = User.query.get_or_404(user_id)
    return jsonify({
        'id': user.id,
        'username': user.username,
        'full_name': user.full_name,
        'role_id': user.role_id,
    })

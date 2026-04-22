import csv
import io
from datetime import date, datetime

from flask import (Blueprint, abort, flash, jsonify, redirect,
                   render_template, request, url_for, Response)
from flask_login import login_required, current_user
import bcrypt

from models import db, Patient, RendezVous, User, Role
from rbac import has_permission, require_permission, require_role

main_bp = Blueprint('main', __name__)


# ── Dashboard ──────────────────────────────────────────────────────────────────

@main_bp.route('/')
@login_required
def dashboard():
    today = date.today()

    # Stats
    total_patients = Patient.query.count()
    rdv_today = RendezVous.query.filter(
        db.func.date(RendezVous.date_rdv) == today
    ).count()
    blacklisted = Patient.query.filter_by(statut='blacklisté').count()
    unpaid = Patient.query.filter_by(paiement='impayé').count()
    non_serieux = Patient.query.filter_by(serieux='non sérieux').count()

    # Filters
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
        query = query.filter(
            db.or_(
                Patient.nom.ilike(f'%{q_nom}%'),
                Patient.prenom.ilike(f'%{q_nom}%')
            )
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

    # Age filter (post-query)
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

    # Date RDV filter
    if q_date_rdv:
        try:
            rdv_date = datetime.strptime(q_date_rdv, '%Y-%m-%d').date()
            ids_with_rdv = [
                r.patient_id for r in RendezVous.query.filter(
                    db.func.date(RendezVous.date_rdv) == rdv_date
                ).all()
            ]
            patients = [p for p in patients if p.id in ids_with_rdv]
        except ValueError:
            pass

    # RDV du jour
    rdvs_today = (
        RendezVous.query
        .join(Patient)
        .filter(db.func.date(RendezVous.date_rdv) == today)
        .order_by(RendezVous.date_rdv)
        .all()
    )

    can_edit_patients = has_permission('patients', 'write')
    can_delete_patients = has_permission('patients', 'delete')
    can_view_paiement = has_permission('billing', 'read')
    can_edit_paiement = has_permission('billing', 'write')
    can_manage_rdv = has_permission('rdv', 'write')

    return render_template(
        'dashboard.html',
        patients=patients,
        rdvs_today=rdvs_today,
        total_patients=total_patients,
        rdv_today=rdv_today,
        blacklisted=blacklisted,
        unpaid=unpaid,
        non_serieux=non_serieux,
        today=today,
        can_edit_patients=can_edit_patients,
        can_delete_patients=can_delete_patients,
        can_view_paiement=can_view_paiement,
        can_edit_paiement=can_edit_paiement,
        can_manage_rdv=can_manage_rdv,
        filters={
            'nom': q_nom, 'age_min': q_age_min, 'age_max': q_age_max,
            'statut': q_statut, 'paiement': q_paiement, 'serieux': q_serieux,
            'ville': q_ville, 'date_rdv': q_date_rdv,
        }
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
        return redirect(url_for('main.dashboard'))

    try:
        date_naissance = datetime.strptime(date_naissance_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Format de date invalide.', 'danger')
        return redirect(url_for('main.dashboard'))

    patient = Patient(
        nom=nom, prenom=prenom, date_naissance=date_naissance,
        sexe=sexe, telephone=telephone, adresse=adresse, ville=ville,
        statut=statut, paiement=paiement, serieux=serieux,
        created_by=current_user.id
    )
    db.session.add(patient)
    db.session.commit()
    flash(f'Patient {nom} {prenom} ajouté avec succès.', 'success')
    return redirect(url_for('main.dashboard'))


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
            return redirect(url_for('main.dashboard'))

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
    return redirect(url_for('main.dashboard'))


@main_bp.route('/patients/<int:patient_id>/delete', methods=['POST'])
@login_required
@require_permission('patients', 'delete')
def delete_patient(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    db.session.delete(patient)
    db.session.commit()
    flash('Patient supprimé.', 'success')
    return redirect(url_for('main.dashboard'))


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

    if not patient_id or not date_rdv_str:
        flash('Patient et date/heure sont obligatoires.', 'danger')
        return redirect(url_for('main.dashboard'))

    try:
        date_rdv = datetime.strptime(date_rdv_str, '%Y-%m-%dT%H:%M')
    except ValueError:
        flash('Format de date/heure invalide.', 'danger')
        return redirect(url_for('main.dashboard'))

    rdv = RendezVous(
        patient_id=int(patient_id),
        date_rdv=date_rdv,
        motif=motif,
        notes=notes,
        created_by=current_user.id
    )
    db.session.add(rdv)
    db.session.commit()
    flash('Rendez-vous ajouté avec succès.', 'success')
    return redirect(url_for('main.dashboard'))


@main_bp.route('/rdv/<int:rdv_id>/delete', methods=['POST'])
@login_required
@require_permission('rdv', 'delete')
def delete_rdv(rdv_id):
    rdv = RendezVous.query.get_or_404(rdv_id)
    db.session.delete(rdv)
    db.session.commit()
    flash('Rendez-vous supprimé.', 'success')
    return redirect(url_for('main.dashboard'))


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

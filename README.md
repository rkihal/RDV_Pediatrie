# 🩺 RDV Pédiatrie — Système de gestion des rendez-vous

Application web complète de gestion de rendez-vous pour un cabinet de pédiatrie, avec authentification sécurisée et contrôle d'accès par rôles (RBAC).

## ✨ Fonctionnalités

- **Authentification** : Login/Logout sécurisé avec Flask-Login + bcrypt
- **RBAC** : 3 rôles — `admin`, `medecin`, `secretaire`
- **Patients** : CRUD complet (ajouter, modifier, supprimer)
  - Statut : actif / blacklisté / en attente
  - Paiement : payé / impayé
  - Tag sérieux / non sérieux
  - Calcul automatique de l'âge
- **Rendez-vous** : Gestion des RDV par patient, vue du jour
- **Filtres** : Nom, âge, statut, paiement, sérieux, ville, date RDV
- **Dashboard** : Stats en temps réel (total, RDV du jour, blacklistés, impayés)
- **Export CSV** : Compatible Excel (séparateur `;`, encodage UTF-8 BOM)
- **Gestion des utilisateurs** : Interface admin pour créer/modifier/supprimer des utilisateurs

## 🛠️ Stack technique

| Composant | Technologie |
|-----------|-------------|
| Backend | Python 3.x + Flask |
| Base de données | SQLite |
| Authentification | Flask-Login + bcrypt |
| ORM | Flask-SQLAlchemy |
| Frontend | HTML5 / CSS3 / Vanilla JS |
| Icônes | Font Awesome 6 |

## 🚀 Installation et démarrage

### Prérequis
- Python 3.8+

### Étapes

```bash
# 1. Cloner le dépôt
git clone https://github.com/rkihal/RDV_Pediatrie.git
cd RDV_Pediatrie

# 2. Créer un environnement virtuel
python -m venv venv
source venv/bin/activate      # Linux/Mac
# venv\Scripts\activate       # Windows

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Initialiser la base de données
python init_db.py

# 5. Lancer l'application
python app.py
```

Ouvrir **http://localhost:5000** dans votre navigateur.

### Compte par défaut
| Champ | Valeur |
|-------|--------|
| Identifiant | `admin` |
| Mot de passe | `admin123` |

> ⚠️ Changez le mot de passe admin en production !

## 👥 Matrice RBAC

| Rôle | Patients | RDV | Paiement | Utilisateurs |
|------|----------|-----|----------|--------------|
| **admin** | Tout | Tout | Tout | Gérer |
| **medecin** | Lire/Écrire | Tout | Voir | — |
| **secretaire** | Lire/Écrire | Tout | — | — |

## 📁 Structure du projet

```
RDV_Pediatrie/
├── app.py              # Application Flask (factory)
├── config.py           # Configuration
├── models.py           # Modèles SQLAlchemy
├── auth.py             # Blueprint authentification
├── routes.py           # Blueprint routes principales
├── rbac.py             # Décorateurs RBAC
├── init_db.py          # Initialisation DB + seed
├── requirements.txt    # Dépendances Python
├── templates/
│   ├── base.html       # Template de base (navbar, alerts)
│   ├── login.html      # Page de connexion
│   ├── dashboard.html  # Tableau de bord principal
│   ├── admin_users.html# Gestion des utilisateurs (admin)
│   ├── 403.html        # Erreur accès refusé
│   └── 404.html        # Erreur page introuvable
└── static/
    └── style.css       # Feuille de styles
```

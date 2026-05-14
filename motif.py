"""Canonical bucketing for free-text RDV motifs.

The schema stores motif as free text. Reports must compare across motifs, so
we map each motif to a small canonical bucket using case-insensitive substring
match. Order of buckets matters: more specific matches first.
"""
from sqlalchemy import case, or_

from models import RendezVous


BUCKETS = [
    ('Vaccin',       ['vaccin', 'vacc', 'ror', 'dtp', 'bcg', 'hexa', 'penta',
                      'prevenar', 'rotavirus', 'rappel']),
    ('Suivi',        ['suivi', 'contrôle', 'controle', 'bien', 'visite']),
    ('Urgence',      ['urgence', 'fièvre', 'fievre', 'gastro', 'bronch',
                      'rhino', 'angine', 'otite']),
    ('Certificat',   ['certificat', 'attestation', 'sport']),
    ('Consultation', ['consult']),
]

DEFAULT_BUCKET = 'Autre'


def bucket_of(motif: str) -> str:
    """Map a free-text motif to its canonical bucket."""
    if not motif:
        return DEFAULT_BUCKET
    m = motif.lower()
    for name, keywords in BUCKETS:
        if any(kw in m for kw in keywords):
            return name
    return DEFAULT_BUCKET


def motif_matches(bucket_name: str):
    """Build a SQLAlchemy filter expression: RendezVous.motif matches bucket."""
    keywords = next((kws for n, kws in BUCKETS if n == bucket_name), None)
    if not keywords:
        raise ValueError(f'Unknown motif bucket: {bucket_name}')
    return or_(*[RendezVous.motif.ilike(f'%{kw}%') for kw in keywords])


def bucket_case_expression():
    """Build a SQL CASE expression mapping RendezVous.motif → bucket name.

    Use as: query.add_columns(motif.bucket_case_expression().label('bucket'))
    or as a GROUP BY target.
    """
    whens = []
    for name, keywords in BUCKETS:
        cond = or_(*[RendezVous.motif.ilike(f'%{kw}%') for kw in keywords])
        whens.append((cond, name))
    return case(*whens, else_=DEFAULT_BUCKET)

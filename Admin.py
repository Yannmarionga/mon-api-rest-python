from flask import Flask, jsonify, request, render_template_string

app = Flask(__name__)

# Base de données des communes officielles de Likasi
communes_likasi = ["LIKASI", "PANDA", "SHITURU", "KIKULA"]

# Liste complète des patrouilles avec leurs codes et leurs rapports
patrouilles = [
    {"id": 1, "nom": "Patrouille Alpha", "commune": "LIKASI", "code_acces": "ALP2026", "rapports": []},
    {"id": 2, "nom": "Patrouille Bravo", "commune": "KIKULA", "code_acces": "KIK2026", "rapports": []},
    {"id": 3, "nom": "Patrouille Charlie", "commune": "SHITURU", "code_acces": "CHA2026", "rapports": []},
]

# --- PARENT D'ADMINISTRATION (INTERFACE WEB) ---
HTML_ADMIN = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Console Admin - Police Likasi</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #f4f6f9; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
        .navbar { background-color: #0A1931; }
        .card-header { background-color: #0A1931; color: white; fontWeight: bold; }
        .badge-commune { background-color: #F5C518; color: #0A1931; font-weight: bold; }
        .table-responsive { background: white; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }
    </style>
</head>
<body>

<nav class="navbar navbar-dark shadow-sm mb-4">
    <div class="container">
        <a class="navbar-brand d-flex align-items-center" href="#">
            <span class="fs-4 fw-bold text-uppercase" style="letter-spacing: 1px;"> Commissariat Likasi — Console Superviseur</span>
        </a>
    </div>
</nav>

<div class="container">
    <div class="row">
        <div class="col-xl-6 mb-4">
            <div class="card border-0 shadow-sm">
                <div class="card-header border-0 py-3">
                    <h5 class="mb-0"><i class="bi bi-geo-alt"></i> Localisation & Déploiement</h5>
                </div>
                <div class="card-body p-0">
                    <div class="table-responsive">
                        <table class="table table-hover align-middle mb-0">
                            <thead class="table-light">
                                <tr>
                                    <th>Unité</th>
                                    <th>Secteur / Commune</th>
                                    <th>Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for p in patrouilles %}
                                <tr>
                                    <td><strong>{{ p.nom }}</strong></td>
                                    <td><span class="badge badge-commune px-3 py-2 fs-6">{{ p.commune }}</span></td>
                                    <td>
                                        <form action="/admin/attribuer" method="POST" class="d-flex gap-2">
                                            <input type="hidden" name="patrouille_id" value="{{ p.id }}">
                                            <select name="commune" class="form-select form-select-sm" required>
                                                {% for c in communes %}
                                                <option value="{{ c }}" {% if c == p.commune %}selected{% endif %}>{{ c }}</option>
                                                {% endfor %}
                                            </select>
                                            <button type="submit" class="btn btn-sm btn-dark text-nowrap">Réaffecter</button>
                                        </form>
                                    </td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>

        <div class="col-xl-6 mb-4">
            <div class="card border-0 shadow-sm">
                <div class="card-header border-0 py-3">
                    <h5 class="mb-0"> Transmission des Rapports (Terrain)</h5>
                </div>
                <div class="card-body" style="max-height: 500px; overflow-y: auto;">
                    {% set total_rapports = [] %}
                    {% for p in patrouilles %}
                        {% for r in p.rapports %}
                            <div class="card mb-3 border-start border-success border-4 shadow-sm">
                                <div class="card-body py-3">
                                    <div class="d-flex justify-content-between align-items-center mb-2">
                                        <h6 class="text-primary mb-0 fw-bold">{{ p.nom }} <span class="text-muted text-capitalize fs-7">({{ p.commune }})</span></h6>
                                        <span class="badge bg-light text-dark border"><i class="bi bi-clock"></i> Reçu à : {{ r.date }}</span>
                                    </div>
                                    <p class="mb-0 text-secondary" style="font-size: 15px;">{{ r.contenu }}</p>
                                </div>
                            </div>
                            {% if total_rapports.append(1) %}{% endif %}
                        {% endfor %}
                    {% endfor %}

                    {% if total_rapports|length == 0 %}
                        <div class="text-center py-5 text-muted">
                            <p class="mb-0 fs-5">Aucun rapport n'a été transmis pour le moment.</p>
                        </div>
                    {% endif %}
                </div>
            </div>
        </div>
    </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""


# --- ROUTES API POUR LE MOBILE ---

@app.route('/api/patrouilles', methods=['GET'])
def obtenir_patrouilles():
    return jsonify([{k: v for k, v in p.items() if k != 'code_acces'} for p in patrouilles])


@app.route('/api/patrouilles/attribuer', methods=['POST'])
def attribuer_commune_api():
    data = request.json
    p_id = data.get('patrouille_id')
    nouvelle_commune = data.get('commune')
    if nouvelle_commune not in communes_likasi:
        return jsonify({"erreur": "Commune non valide"}), 400
    for p in patrouilles:
        if p['id'] == p_id:
            p['commune'] = nouvelle_commune
            return jsonify({"status": "succes"})
    return jsonify({"erreur": "Patrouille introuvable"}), 404


@app.route('/api/rapports/envoyer', methods=['POST'])
def recevoir_rapport():
    data = request.json
    p_id = data.get('patrouille_id')
    code_saisi = data.get('code_acces')
    texte_rapport = data.get('contenu')
    heure = data.get('date')

    for p in patrouilles:
        if p['id'] == p_id:
            if p['code_acces'] != code_saisi:
                return jsonify({"erreur": "Code incorrect"}), 401
            p['rapports'].append({"contenu": texte_rapport, "date": heure})
            return jsonify({"status": "succes"})
    return jsonify({"erreur": "Patrouille introuvable"}), 404


# --- ROUTES POUR L'INTERFACE WEB ADMINISTRATEUR ---

@app.route('/admin')
def index_admin():
    # Affiche la console web avec l'état en temps réel des patrouilles et de leurs localisations
    return render_template_string(HTML_ADMIN, patrouilles=patrouilles, communes=communes_likasi)


@app.route('/admin/attribuer', methods=['POST'])
def attribuer_commune_admin():
    # Permet à l'administrateur de réaffecter une patrouille à un autre secteur
    p_id = int(request.form.get('patrouille_id'))
    nouvelle_commune = request.form.get('commune')

    for p in patrouilles:
        if p['id'] == p_id:
            p['commune'] = nouvelle_commune
            break

    # Redirection vers la page d'accueil admin mise à jour
    return f'<script>window.location.href="/admin";</script>'


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)





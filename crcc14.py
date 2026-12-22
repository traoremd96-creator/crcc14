from flask import Flask, render_template_string, request, redirect, session, Response, send_from_directory
import database as sqlite3, csv, io, os
from werkzeug.utils import secure_filename
from datetime import datetime, date

app = Flask(__name__)
app.secret_key = 'crcc14-secret'
PASSWORD = 'crcc14'
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def generer_matricule():
  
    conn = sqlite3.connect('employes.db')
    cur = conn.cursor()
    cur.execute("SELECT matricule FROM employes")
    nums = []
    for (m,) in cur.fetchall():
      if m and m.startswith('CRCC-'):
            try:
                nums.append(int(m.split('-')[1]))
            except:
                pass
    conn.close()
    n = max(nums)+1 if nums else 1
    return f"CRCC-{n:03d}"
def init_db():
    conn = sqlite3.connect('employes.db')
    conn.execute('''CREATE TABLE IF NOT EXISTS employes
                 (id INTEGER PRIMARY KEY, nom TEXT, prenom TEXT, poste TEXT,
                  telephone TEXT, salaire INTEGER, base_vie TEXT, photo TEXT, dossier TEXT, matricule TEXT, statut TEXT, motif_licenciement TEXT, date_licenciement TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS permissions
                 (id INTEGER PRIMARY KEY, nom_prenom TEXT, telephone TEXT, fonction TEXT,
                  date_depart TEXT, date_arrivee TEXT, motif TEXT, nb_jours TEXT, observations TEXT, signature TEXT, date_retour_reel TEXT, statut TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS avertissements
                 (id INTEGER PRIMARY KEY, nom_prenom TEXT, telephone TEXT, fonction TEXT,
                  date_avert TEXT, motif TEXT, gravite TEXT, observations TEXT, signature TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS recruts
    (id INTEGER PRIMARY KEY, nom TEXT, prenom TEXT, telephone TEXT, poste_souhaite TEXT,
    base_vie TEXT, salaire_souhaite INTEGER, experience TEXT, statut TEXT)''')
         
    conn.execute('''CREATE TABLE IF NOT EXISTS bloc_notes
                 (id INTEGER PRIMARY KEY, nom_prenom TEXT, telephone TEXT, base_vie TEXT, type_note TEXT,
                  titre TEXT, message TEXT, date_note TEXT, statut TEXT, reponse TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS appels_offre
                 (id INTEGER PRIMARY KEY, titre TEXT, numero TEXT, categorie TEXT, base_vie TEXT,
                  date_publication TEXT, date_limite TEXT, budget TEXT, description TEXT, dossier TEXT, statut_manuel TEXT)''')
    for col in ["photo TEXT","dossier TEXT","matricule TEXT","statut TEXT","motif_licenciement TEXT","date_licenciement TEXT"]:
        try: conn.execute(f"ALTER TABLE employes ADD COLUMN IF NOT EXISTS {col}")
        except: pass 
    try: conn.execute("ALTER TABLE permissions ADD COLUMN IF NOT EXISTS date_retour_reel TEXT")
    except: pass
    try: conn.execute("ALTER TABLE permissions ADD COLUMN IF NOT EXISTS statut TEXT")
    except: pass
    for tbl, col in [("recruts","date_recrutement TEXT"),("recruts","cv TEXT"),("recruts","dossier TEXT"),("recruts","date_naissance TEXT"),("recruts","adresse TEXT"),("recruts","statut TEXT"),("bloc_notes","reponse TEXT"),("appels_offre","dossier TEXT"),("appels_offre","statut_annuel TEXT"), ("recruts","observations TEXT"), ("recruts","photo TEXT")]:
      
        try: conn.execute(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS {col}")
        except: pass
    conn.commit(); conn.close()

init_db()
def is_admin(): return session.get('admin') == True
def save_file(f):
    if f and f.filename != '':
        filename = secure_filename(f.filename)
        f.save(os.path.join(UPLOAD_FOLDER, filename))
        return filename
    return ''
def get_base_vie(form):
    bv = form.get('base_vie','Conakry')
    if bv == 'Autre':
        autre = form.get('base_vie_autre','').strip()
        if autre: return autre
    return bv
BASES = ['Feredou','Kiridou','Dubreka','Boffa','Dobhali','Kourakoto','Conakry']
def is_licencie(e):
    try:
        s = (e[10] or '').lower()
        return 'licenci' in s or 'renvoy' in s
    except: return False

# ===== APPEL D'OFFRE : VALIDE ou EXPIRÉ =====
def statut_appel(date_limite, statut_manuel):
    # Si on a forcé Annulé / Attribué, on garde ça
    if statut_manuel and 'Annul' in statut_manuel:
        return "⚫ ANNULÉ"
    if statut_manuel and 'Attribu' in statut_manuel:
        return "🔵 ATTRIBUÉ"
    try:
        d_lim = datetime.strptime(date_limite, '%Y-%m-%d').date()
        auj = date.today()
        if auj <= d_lim:
            jours = (d_lim - auj).days
            if jours == 0:
                return "✅ VALIDE — Dernier jour aujourd'hui !"
            elif jours == 1:
                return "✅ VALIDE — Il reste 1 jour"
            else:
                return f"✅ VALIDE — Il reste {jours} jours"
        else:
            retard = (auj - d_lim).days
            if retard == 1:
                return "🔴 EXPIRÉ — Délai passé depuis 1 jour"
            else:
                return f"🔴 EXPIRÉ — Délai passé depuis {retard} jours"
    except:
        return "✅ VALIDE"
def is_expire(date_limite, statut_manuel):
    if statut_manuel and ('Annul' in statut_manuel or 'Attribu' in statut_manuel):
        return False
    try:
        return date.today() > datetime.strptime(date_limite, '%Y-%m-%d').date()
    except: return False

def calculer_jours(d1_str, d2_str):
    try:
        d1 = datetime.strptime(d1_str, '%Y-%m-%d'); d2 = datetime.strptime(d2_str, '%Y-%m-%d')
        diff = (d2 - d1).days + 1
        return "Dates invalides" if diff < 0 else ("1 jour" if diff == 1 else f"{diff} jours")
    except: return ""
def calculer_statut(date_arrivee, date_retour_reel):
    try:
        d_arr = datetime.strptime(date_arrivee, '%Y-%m-%d').date()
        if date_retour_reel:
            d_reel = datetime.strptime(date_retour_reel, '%Y-%m-%d').date()
            if d_reel > d_arr: return f"🔴 N'a pas respecté le délai - {(d_reel-d_arr).days} jour(s) de retard"
            return "✅ Délai respecté"
        auj = date.today()
        if auj > d_arr: return f"🔴 N'a pas respecté le délai - {(auj-d_arr).days} jour(s) de retard"
        return "✅ Délai respecté / En cours"
    except: return "✅ Délai respecté"

PRINT_PORTRAIT = '''
@page { size: A4 portrait; margin: 10mm 12mm 10mm 12mm; }
@media print{ .no-print{ display:none !important; } html, body{ background:white !important; margin:0 !important; padding:0 !important; -webkit-print-color-adjust:exact; print-color-adjust:exact; } .fiche{ border:1.5px solid #000 !important; margin:0 auto !important; padding:14px 18px !important; max-width:100% !important; width:100% !important; box-shadow:none !important; page-break-inside:avoid !important; break-inside:avoid !important; } .fiche-all{ page-break-after:always !important; break-after:page !important; page-break-inside:avoid !important; } .fiche-all:last-child{ page-break-after:auto !important; break-after:auto !important; } table td{ padding:7px 10px !important; font-size:12.5px !important; } .header{ padding-bottom:6px !important; } .header h1{ font-size:24px !important; margin:0 !important; } .titre{ padding:8px !important; font-size:16px !important; margin:10px 0 !important; } .barre{ display:none !important; } .valide-print{ background:#dcfce7 !important; color:#166534 !important; } .expire-print{ background:#fee2e2 !important; color:#991b1b !important; } }
'''
PRINT_PAYSAGE = '''
@page { size: A4 landscape; margin: 10mm 12mm 10mm 12mm; }
@media print{ .no-print{ display:none !important; } html, body{ background:white !important; margin:0 !important; padding:0 !important; -webkit-print-color-adjust:exact; print-color-adjust:exact; } .fiche{ border:1.5px solid #000 !important; margin:0 auto !important; padding:14px 18px !important; max-width:100% !important; width:100% !important; box-shadow:none !important; page-break-inside:avoid !important; break-inside:avoid !important; } table th{ padding:7px !important; font-size:11px !important; } table td{ padding:6px 7px !important; font-size:11.5px !important; } .header{ padding-bottom:6px !important; } .header h1{ font-size:24px !important; margin:0 !important; } .titre{ padding:8px !important; font-size:15px !important; margin:10px 0 !important; } .barre{ display:none !important; } .valide-print{ background:#dcfce7 !important; color:#166534 !important; } .expire-print{ background:#fee2e2 !important; color:#991b1b !important; } }
'''
STYLE = '''
<style>body::before{
content:"";
position:fixed;
top:50%; left:50%;
transform:translate(-50%,-50%);
width:550px; height:550px;
background-image:url('https://raw.githubusercontent.com/traoremd96-creator/crcc14/main/WhatsApp%20Image%202026-12-14%20at%2015.45.05.jpeg');
background-size:contain;
background-repeat:no-repeat;
background-position:center;
opacity:0.08;
z-index:-1;
pointer-events:none;
}
*{box-sizing:border-box; font-family:'Segoe UI',Arial}
body{background:#eef3fb; margin:0}
.topbar{background:#0d47a1; color:white; padding:14px 20px; display:flex; justify-content:space-between; align-items:center}
.logo{font-weight:800; font-size:22px} .logo span{color:#90caf9}
.nav{background:white; padding:12px; display:flex; gap:10px; justify-content:center; flex-wrap:wrap}
.nav a{text-decoration:none; padding:10px 18px; border-radius:100px; font-weight:700; font-size:13px}
.nav .blue-light{background:#e3f2fd; color:#0d47a1} .nav .red{background:#fee2e2; color:#991b1b} .nav .logout{background:#f0f0f0; color:#333} .nav .green{background:#dcfce7; color:#166534} .nav .yellow{background:#fef9c3; color:#854d0e} .nav .purple{background:#ede9fe; color:#6d28d9}
.container{max-width:1180px; margin:22px auto; padding:0 16px}
.hero{background:linear-gradient(120deg,#0d47a1,#1976d2,#42a5f5); color:white; padding:28px; border-radius:22px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap}
.card{background:white; padding:22px; border-radius:20px; margin-bottom:16px; box-shadow:0 2px 12px rgba(13,71,161,0.06)}
.grid{display:grid; grid-template-columns:1fr 1fr; gap:12px} .grid-full{grid-column:1/3}
label{font-size:11px; font-weight:800; color:#0d47a1} input,select,textarea{width:100%; padding:12px 14px; border:1.5px solid #e3f2fd; border-radius:12px; font-size:14px; background:#f8fbff}
.btn-main{background:#0d47a1; color:white; border:none; padding:14px; border-radius:12px; width:100%; font-weight:800; cursor:pointer; font-size:15px}
.btn-retour{background:white; color:#0d47a1; border:2px solid #0d47a1; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800; display:inline-block}
.btn-apercu{background:#1976d2; color:white; padding:12px 20px; border-radius:12px; text-decoration:none; font-weight:800; display:inline-block; border:none; cursor:pointer}
.search{display:flex; gap:10px; background:#e3f2fd; padding:10px; border-radius:14px; flex-wrap:wrap} .search input{flex:1; background:white; min-width:180px}
.btn-search{background:#0d47a1; color:white; border:none; padding:12px 20px; border-radius:12px; font-weight:700}
.btn-excel{background:#0d47a1; color:white; padding:11px 16px; border-radius:12px; text-decoration:none; font-weight:700}
table{width:100%; border-collapse:collapse} th{text-align:left; font-size:12px; color:#0d47a1; padding:12px; border-bottom:2px solid #e3f2fd} td{padding:14px 12px; border-bottom:1px solid #f5f5f5; vertical-align:top}
.avatar{width:44px; height:44px; border-radius:12px; object-fit:cover} .avatar-txt{width:44px; height:44px; background:#e3f2fd; color:#0d47a1; border-radius:12px; display:inline-flex; align-items:center; justify-content:center; font-weight:800}
.pill{background:#e3f2fd; color:#0d47a1; padding:5px 11px; border-radius:100px; font-size:12px; font-weight:700}
.pill-red{background:#fee2e2; color:#991b1b; padding:6px 12px; border-radius:100px; font-size:12px; font-weight:800}
.pill-green{background:#dcfce7; color:#166534; padding:6px 12px; border-radius:100px; font-size:12px; font-weight:800}
.pill-blue{background:#dbeafe; color:#0d47a1; padding:6px 12px; border-radius:100px; font-size:13px; font-weight:800}
.pill-orange{background:#ffedd5; color:#9a3412; padding:6px 12px; border-radius:100px; font-size:12px; font-weight:800}
.pill-yellow{background:#fef9c3; color:#854d0e; padding:6px 12px; border-radius:100px; font-size:12px; font-weight:800}
.pill-purple{background:#ede9fe; color:#6d28d9; padding:6px 12px; border-radius:100px; font-size:12px; font-weight:800}
.btn-mini{padding:8px 12px; border-radius:10px; text-decoration:none; font-size:13px; font-weight:700; display:inline-block}
.btn-edit{background:#e3f2fd; color:#0d47a1} .btn-del{background:#fee2e2; color:#991b1b} .btn-doc{background:#e3f2fd; color:#0d47a1} .btn-print{background:#0d47a1; color:white} .btn-retour-reel{background:#1976d2; color:white} .btn-embaucher{background:#16a34a; color:white} .btn-rejeter{background:#dc2626; color:white} .btn-licencier{background:#dc2626; color:white} .btn-reintegrer{background:#16a34a; color:white}
.kpis{display:grid; grid-template-columns:1fr 1fr 1fr 1fr; gap:14px; margin:16px 0} .kpi{background:white; padding:18px; border-radius:18px; border-top:4px solid #0d47a1} .kpi b{font-size:24px; color:#0d47a1}
/* LICENCIÉ */
tr.licencie{ background:#fee2e2 !important; } tr.licencie td{ background:#fee2e2 !important; color:#991b1b !important; border-bottom:1px solid #fecaca !important; } tr.licencie td b{ color:#991b1b !important; }
/* APPEL D'OFFRE : VALIDE VERT / EXPIRÉ ROUGE */
tr.valide{ background:#f0fdf4 !important; } tr.valide td{ background:#f0fdf4 !important; color:#166534 !important; border-bottom:1px solid #bbf7d0 !important; }
tr.expire{ background:#fee2e2 !important; } tr.expire td{ background:#fee2e2 !important; color:#991b1b !important; border-bottom:1px solid #fecaca !important; }
tr.expire td b{ color:#991b1b !important; }
.badge-valide{ background:#16a34a; color:white; padding:6px 12px; border-radius:100px; font-size:11px; font-weight:800; white-space:nowrap; }
.badge-expire{ background:#dc2626; color:white; padding:6px 12px; border-radius:100px; font-size:11px; font-weight:800; white-space:nowrap; }
.badge-licencie{ background:#dc2626; color:white; padding:5px 10px; border-radius:100px; font-size:11px; font-weight:800; white-space:nowrap; }
.badge-actif{ background:#dcfce7; color:#166534; padding:5px 10px; border-radius:100px; font-size:11px; font-weight:800; white-space:nowrap; }
.note-card{background:#fffbeb; border:1px solid #fde68a; border-left:5px solid #eab308; padding:16px; border-radius:14px; margin-bottom:12px}
.note-card.critique{background:#fef2f2; border-color:#fecaca; border-left-color:#dc2626}
.note-card.suggestion{background:#f0fdf4; border-color:#bbf7d0; border-left-color:#16a34a}
.note-card.felicitation{background:#eff6ff; border-color:#bfdbfe; border-left-color:#0d47a1}
@media print{ .no-print{display:none !important} }
@media(max-width:650px){.grid{grid-template-columns:1fr} .grid-full{grid-column:1} .kpis{grid-template-columns:1fr 1fr}}
</style>
'''
PAGE_LOGIN = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{font-family:Arial; background:#0d47a1; display:flex; justify-content:center; align-items:center; min-height:100vh; margin:0} .card{background:white; padding:32px; border-radius:24px; width:380px; text-align:center} input{width:100%; padding:14px; margin:10px 0; border:1.5px solid #e3f2fd; border-radius:14px; box-sizing:border-box} button{background:#0d47a1; color:white; border:none; padding:14px; border-radius:14px; width:100%; font-weight:800}</style></head><body>
<div class="card"><h1 style="color:#0d47a1">CRCC<span style="color:#1976d2">14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Conakry - Guinée</p><h3>🔐 Espace Admin</h3><form method="POST"><input type="password" name="password" placeholder="Mot de passe" required><button>Entrer →</button></form><p style="font-size:12px; color:#aaa">Mot de passe : crcc14</p>{% if error %}<p style="color:red">{{ error }}</p>{% endif %}</div></body></html>
'''
NAV = '''
<div class="nav no-print"><a href="/" class="logout">👷 Employés</a><a href="/recruts" class="green">🆕 Recruts</a><a href="/permissions" class="blue-light">📋 Permission</a><a href="/avertissements" class="red">⚠️ Avertissement</a><a href="/bloc-note" class="yellow">📝 Bloc-Note</a><a href="/appels-offre" class="purple">📢 Appel d'Offre</a><a href="/export_excel" class="logout">📗 Excel</a></div>
'''

# ===== PAGE EMPLOYÉS =====
PAGE = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">''' + STYLE + '''</head><body>
<div class="topbar no-print"><div class="logo"  style="margin:0 auto; text-align:center;">CRCC<span>14</span></div><div>👤 Admin &nbsp; <a href="/logout" style="color:#90caf9; text-decoration:none; font-weight:700">Déconnexion</a></div></div>
''' + NAV + '''
<div class="container"><div class="hero no-print"><div><h1>Gestion des Employés<div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Feredou • Kiridou • Dubreka • Boffa • Dobhali • Kourakoto • Conakry</p></div><div style="background:white; color:#0d47a1; padding:8px 14px; border-radius:100px; font-weight:800">{{ total }} Employés • ✅ {{ nb_actifs }} Actifs • 🔴 {{ nb_licencies }} Licenciés • 📢 {{ total_appels }} Appels d'Offre</div></div>
<div class="kpis no-print"><div class="kpi"><b>{{ total }}</b><p>👷 Employés</p></div><div class="kpi" style="border-top-color:#16a34a"><b style="color:#16a34a">✅ {{ nb_actifs }}</b><p>Actifs</p></div><div class="kpi" style="border-top-color:#dc2626"><b style="color:#dc2626">🔴 {{ nb_licencies }}</b><p>Licenciés</p></div><div class="kpi" style="border-top-color:#7c3aed"><b style="color:#6d28d9">📢 {{ nb_appels_valides }} Valides / {{ nb_appels_expires }} Expirés</b><p>Appels d'Offre</p></div></div>
<div class="card no-print" style="background:#f5f3ff; border:2px solid #7c3aed"><h3>📢 Appel d'Offre ? <a href="/appels-offre" style="color:#6d28d9">→ Aller aux Appels d'Offre</a></h3><p>Un nouvel appel d'offre ? Enregistre-le. Il sera <b style="color:#16a34a">✅ VALIDE en vert</b> tant que le délai n'est pas passé, et <b style="color:#dc2626">🔴 EXPIRÉ en rouge</b> automatiquement quand la date limite est passée.</p></div>
<div class="card no-print"><h3>➕ Nouvel Employé</h3><form method="POST" action="/ajouter" enctype="multipart/form-data"><div class="grid">
<div><label>NOM</label><input name="nom" required></div><div><label>PRÉNOM</label><input name="prenom" required></div>
<div><label>POSTE / FONCTION</label><input name="poste" required></div><div><label>TÉLÉPHONE</label><input name="telephone" required></div>
<div><label>MATRICULE</label><input name="matricule" placeholder="CRCC14-001"></div>
<div><label>🏠 BASE VIE</label><select name="base_vie" id="base_vie" onchange="checkAutre()"><option value="">-- Choisir --</option><option>Feredou</option><option>Kiridou</option><option>Dubreka</option><option>Boffa</option><option>Dobhali</option><option>Kourakoto</option><option selected>Conakry</option><option value="Autre">Autre</option></select><div id="autre_div" style="display:none; margin-top:8px"><input name="base_vie_autre" id="base_vie_autre" placeholder="✏️ Écris la Base Vie..."></div></div>
<div><label>SALAIRE (GNF)</label><input name="salaire" type="number" required></div><div><label>📸 PHOTO</label><input type="file" name="photo" accept="image/*"></div>
<div><label>📁 DOSSIER</label><input type="file" name="dossier"></div><div class="grid-full"><button class="btn-main">+ Ajouter</button></div></div></form></div>
<script>function checkAutre(){var s=document.getElementById('base_vie');var d=document.getElementById('autre_div');var i=document.getElementById('base_vie_autre');if(s.value=='Autre'){d.style.display='block';i.required=true;i.focus();}else{d.style.display='none';i.required=false;}}</script>
<div class="card"><div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px"><h3>👥 Tous les Employés ({{ total }})</h3><div class="no-print" style="display:flex; gap:10px"><a href="/export_excel?base_vie={{ base_vie_filtre }}" class="btn-excel">📗 Excel</a><a href="/apercu/employes?base_vie={{ base_vie_filtre }}&statut={{ filtre_statut }}" target="_blank" class="btn-apercu">👁️ Aperçu — Paysage</a></div></div>
<div class="no-print" style="background:#fee2e2; padding:12px; border-radius:12px; margin-top:12px; display:flex; gap:8px; flex-wrap:wrap; align-items:center"><b style="color:#991b1b">STATUT :</b>
<a href="/?base_vie={{ base_vie_filtre }}&q={{ q }}" style="background:{% if not filtre_statut %}#0d47a1{% else %}white{% endif %}; color:{% if not filtre_statut %}white{% else %}#0d47a1{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">Tout ({{ total_all }})</a>
<a href="/?base_vie={{ base_vie_filtre }}&q={{ q }}&statut=Actif" style="background:{% if filtre_statut=='Actif' %}#16a34a{% else %}white{% endif %}; color:{% if filtre_statut=='Actif' %}white{% else %}#166534{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">✅ Actifs ({{ nb_actifs_all }})</a>
<a href="/?base_vie={{ base_vie_filtre }}&q={{ q }}&statut=Licencié" style="background:{% if filtre_statut=='Licencié' %}#dc2626{% else %}white{% endif %}; color:{% if filtre_statut=='Licencié' %}white{% else %}#991b1b{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">🔴 Licenciés ({{ nb_licencies_all }})</a></div>
<div class="no-print" style="background:#e3f2fd; padding:14px; border-radius:14px; margin-top:12px"><label>🏠 BASE VIE :</label>
<form method="GET" action="/" style="display:flex; gap:10px; margin-top:8px; flex-wrap:wrap"><input type="hidden" name="statut" value="{{ filtre_statut }}"><select name="base_vie" onchange="this.form.submit()" style="flex:1; min-width:200px; background:white; font-weight:700; color:#0d47a1; border:2px solid #0d47a1"><option value="">🏠 Toutes — {{ total_all }}</option><option value="Feredou" {% if base_vie_filtre=='Feredou' %}selected{% endif %}>Feredou</option><option value="Kiridou" {% if base_vie_filtre=='Kiridou' %}selected{% endif %}>Kiridou</option><option value="Dubreka" {% if base_vie_filtre=='Dubreka' %}selected{% endif %}>Dubreka</option><option value="Boffa" {% if base_vie_filtre=='Boffa' %}selected{% endif %}>Boffa</option><option value="Dobhali" {% if base_vie_filtre=='Dobhali' %}selected{% endif %}>Dobhali</option><option value="Kourakoto" {% if base_vie_filtre=='Kourakoto' %}selected{% endif %}>Kourakoto</option><option value="Conakry" {% if base_vie_filtre=='Conakry' %}selected{% endif %}>Conakry</option>{% for autre in autres_bases %}<option value="{{ autre }}" {% if base_vie_filtre==autre %}selected{% endif %}>{{ autre }}</option>{% endfor %}</select><input type="hidden" name="q" value="{{ q }}"><button class="btn-search">Filtrer</button><a href="/" style="background:#888; color:white; padding:12px 16px; border-radius:12px; text-decoration:none; font-weight:700">Tout voir</a></form></div>
<form method="GET" action="/" class="search no-print" style="margin-top:12px"><input type="hidden" name="base_vie" value="{{ base_vie_filtre }}"><input type="hidden" name="statut" value="{{ filtre_statut }}"><input name="q" value="{{ q }}" placeholder="🔍 Rechercher..."><button class="btn-search">Rechercher</button></form>
<table><tr><th>Employé</th><th>Fonction</th><th>Matricule</th><th>Base Vie</th><th>Téléphone</th><th>Salaire</th><th>⚠️ Avert.</th><th>Statut</th><th class="no-print">Dossier</th><th class="no-print">Action</th></tr>
{% for e in employes %}
{% set nom_complet = e[1] + ' ' + e[2] %}
{% set nb = nb_avert.get(nom_complet, 0) %}
{% set lic = is_licencie(e) %}
<tr class="{% if lic %}licencie{% endif %}">
<td><div style="display:flex; gap:10px; align-items:center">{% if e[7] %}<img src="/uploads/{{ e[7] }}" class="avatar">{% else %}<span class="avatar-txt">{{ e[1][0] }}</span>{% endif %}<div><b>{{ e[1] }} {{ e[2] }}</b>{% if lic %}<br><span class="badge-licencie">🔴 LICENCIÉ</span><br><small>{{ e[11] or '' }}</small>{% endif %}</div></div></td>
<td>{{ e[3] }}</td><td>{{ e[9] or '-' }}</td><td><span class="pill">{{ e[6] }}</span></td><td>{{ e[4] }}</td><td><b>{{ e[5] }} GNF</b></td>
<td>{% if nb == 0 %}<span class="pill-green">✅ 0</span>{% elif nb == 1 %}<span class="pill">⚠️ 1</span>{% else %}<span class="pill-red">🔴 {{ nb }}</span>{% endif %}</td>
<td>{% if lic %}<span class="badge-licencie">🔴 LICENCIÉ</span>{% else %}<span class="badge-actif">✅ ACTIF</span>{% endif %}</td>
<td class="no-print">{% if e[8] %}<a href="/uploads/{{ e[8] }}" target="_blank" class="btn-mini btn-doc">📁 Voir</a>{% else %}—{% endif %}</td>
<td class="no-print" style="min-width:170px"><a href="/modifier/{{ e[0] }}" class="btn-mini btn-edit">✏️</a>
{% if lic %}<a href="/reintegrer/{{ e[0] }}" onclick="return confirm('Réintégrer ?')" class="btn-mini btn-reintegrer">✅ Réintégrer</a>{% else %}<a href="/licencier/{{ e[0] }}" class="btn-mini btn-licencier">🔴 Licencier</a>{% endif %}
<br><a href="/supprimer/{{ e[0] }}" onclick="return confirm('Supprimer ?')" class="btn-mini btn-del" style="margin-top:6px">🗑️ Supprimer</a></td></tr>
{% endfor %}</table></div></div></body></html>
'''
PAGE_MODIFIER = '''
<!DOCTYPE html><html><head><meta charset="utf-8">''' + STYLE + '''</head><body>
<div class="topbar"><div class="logo">CRCC<span>14</span></div><a href="/" style="color:#90caf9; text-decoration:none">← Retour</a></div>
<div class="container"><a href="/" class="btn-retour">← Retour</a><br><br>
<div class="card" style="max-width:650px; margin:0 auto"><h3>✏️ Modifier : {{ e[1] }} {{ e[2] }}</h3>
<form method="POST" enctype="multipart/form-data">
<label>NOM</label><input name="nom" value="{{ e[1] }}" required><br><br>
<label>PRÉNOM</label><input name="prenom" value="{{ e[2] }}" required><br><br>
<label>FONCTION</label><input name="poste" value="{{ e[3] }}" required><br><br>
<label>TÉLÉPHONE</label><input name="telephone" value="{{ e[4] }}" required><br><br>
<label>MATRICULE</label><input name="matricule" value="{{ e[9] or '' }}"><br><br>
<label>🏠 BASE VIE</label><select name="base_vie" id="base_vie" onchange="checkAutre()"><option value="">-- Choisir --</option><option {% if e[6]=='Feredou' %}selected{% endif %}>Feredou</option><option {% if e[6]=='Kiridou' %}selected{% endif %}>Kiridou</option><option {% if e[6]=='Dubreka' %}selected{% endif %}>Dubreka</option><option {% if e[6]=='Boffa' %}selected{% endif %}>Boffa</option><option {% if e[6]=='Dobhali' %}selected{% endif %}>Dobhali</option><option {% if e[6]=='Kourakoto' %}selected{% endif %}>Kourakoto</option><option {% if e[6]=='Conakry' %}selected{% endif %}>Conakry</option><option value="Autre" {% if e[6] not in bases %}selected{% endif %}>Autre</option></select>
<div id="autre_div" style="display:{% if e[6] not in bases %}block{% else %}none{% endif %}; margin-top:8px"><input name="base_vie_autre" id="base_vie_autre" value="{% if e[6] not in bases %}{{ e[6] }}{% endif %}"></div><br>
<label>SALAIRE</label><input name="salaire" type="number" value="{{ e[5] }}" required><br><br>
<label>📸 PHOTO</label><input type="file" name="photo"><br><br><label>📁 DOSSIER</label><input type="file" name="dossier"><br><br>
<button class="btn-main">✅ Enregistrer</button></form>
<script>function checkAutre(){var s=document.getElementById('base_vie');var d=document.getElementById('autre_div');if(s.value=='Autre'){d.style.display='block';}else{d.style.display='none';}}</script>
</div></div></body></html>
'''
PAGE_LICENCIER = '''
<!DOCTYPE html><html><head><meta charset="utf-8">''' + STYLE + '''</head><body>
<div class="topbar"><div class="logo">CRCC<span>14</span></div><a href="/" style="color:#90caf9; text-decoration:none">← Retour</a></div>
<div class="container"><a href="/" class="btn-retour">← Retour sans licencier</a><br><br>
<div class="card" style="max-width:650px; margin:0 auto; border:2px solid #dc2626">
<div style="background:#fee2e2; color:#991b1b; padding:14px; border-radius:12px; text-align:center"><h3 style="margin:0">🔴 Licencier : {{ e[1] }} {{ e[2] }}</h3><p style="margin:6px 0 0 0">{{ e[3] }} • {{ e[6] }}</p></div><br>
<form method="POST">
<label>📅 DATE DE LICENCIEMENT *</label><input name="date_licenciement" type="date" value="{{ today }}" required><br><br>
<label>📝 MOTIF *</label><select name="motif_licenciement"><option>Faute grave</option><option>Absences répétées</option><option>Non-respect des consignes de sécurité</option><option>Mauvaise conduite</option><option>Refus de travail</option><option>Fin de contrat</option><option>Abandon de poste</option><option>Vol / Malversation</option><option>Autre</option></select><br><br>
<label>DÉTAIL</label><textarea name="motif_detail" rows="3"></textarea><br><br>
<div style="display:flex; gap:10px"><a href="/" style="flex:1; text-align:center; background:#f0f0f0; color:#333; padding:14px; border-radius:12px; text-decoration:none; font-weight:800">Annuler</a><button style="flex:1; background:#dc2626; color:white; border:none; padding:14px; border-radius:12px; font-weight:800; cursor:pointer">🔴 Confirmer</button></div>
</form></div></div></body></html>
'''

# ===== PAGE APPEL D'OFFRE =====
PAGE_APPELS = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">''' + STYLE + '''</head><body>
<div class="topbar no-print"><div class="logo">CRCC<span>14</span> <span style="font-size:13px; color:#ddd6fe">APPEL D'OFFRE</span></div><a href="/logout" style="color:#90caf9; text-decoration:none; font-weight:700">Déconnexion</a></div>
''' + NAV + '''
<div class="container"><a href="/" class="btn-retour no-print">← Retour aux Employés</a><br class="no-print"><br class="no-print">
<div class="hero no-print" style="background:linear-gradient(120deg,#4c1d95,#7c3aed,#a78bfa)"><div><h1>📢 Appel d'Offre<div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Suivi des délais — Vert = encore valide, Rouge = délai passé</p></div><div style="background:white; color:#6d28d9; padding:8px 14px; border-radius:100px; font-weight:800">{{ total }} Appels • ✅ {{ nb_valides }} Valides • 🔴 {{ nb_expires }} Expirés</div></div><br class="no-print">

<div class="card no-print" style="border:2px solid #7c3aed"><h3>➕ Créer un Appel d'Offre</h3>
<form method="POST" action="/appels-offre/ajouter" enctype="multipart/form-data"><div class="grid">
<div class="grid-full"><label>📌 TITRE DE L'APPEL D'OFFRE *</label><input name="titre" required placeholder="Ex: Fourniture de ciment pour Feredou, Location de camions, Construction..."></div>
<div><label>🔢 NUMÉRO / RÉFÉRENCE</label><input name="numero" placeholder="Ex: AO-2026-001 / CRCC14-AO-01"></div>
<div><label>📂 CATÉGORIE *</label><select name="categorie"><option>Travaux / Construction</option><option>Fourniture de Matériaux</option><option>Location de Matériel / Engins</option><option>Transport / Logistique</option><option>Prestation de Service</option><option>Recrutement / Main d'œuvre</option><option>Autre</option></select></div>
<div><label>🏠 BASE VIE / LIEU *</label><select name="base_vie"><option>Feredou</option><option>Kiridou</option><option>Dubreka</option><option>Boffa</option><option>Dobhali</option><option>Kourakoto</option><option selected>Conakry</option><option>Toutes les Base Vies</option><option>Autre</option></select></div>
<div style="background:#f0fdf4; padding:12px; border-radius:12px; border:2px dashed #16a34a"><label>📅 DATE DE PUBLICATION *</label><input name="date_publication" type="date" value="{{ today }}" required></div>
<div style="background:#fee2e2; padding:12px; border-radius:12px; border:2px dashed #dc2626"><label>⏰ DATE LIMITE / DÉLAI * — C'est cette date qui décide VALIDE ou EXPIRÉ</label><input name="date_limite" type="date" required></div>
<div><label>💰 BUDGET ESTIMÉ / MONTANT</label><input name="budget" placeholder="Ex: 50 000 000 GNF, 25 000 USD..."></div>
<div><label>📁 DOSSIER / CAHIER DES CHARGES (PDF, Word...)</label><input type="file" name="dossier"></div>
<div class="grid-full"><label>📝 DESCRIPTION DÉTAILLÉE *</label><textarea name="description" rows="5" required placeholder="Décris bien : Qu'est-ce qu'on veut ? Quantité ? Qualité ? Où livrer ? Conditions ? Contact ?"></textarea></div>
<div class="grid-full"><button class="btn-main" style="background:#7c3aed">+ Publier l'Appel d'Offre</button></div>
</div></form></div>

<div class="card"><div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:10px"><h3>📢 Tous les Appels d'Offre ({{ total }})</h3><div class="no-print" style="display:flex; gap:10px; flex-wrap:wrap"><a href="/apercu/appels-offre/liste" target="_blank" class="btn-apercu">👁️ Aperçu Liste — Paysage</a><a href="/apercu/appels-offre" target="_blank" class="btn-apercu">👁️ Aperçu Fiches — Portrait</a></div></div>
<div class="no-print" style="padding:12px; border-radius:12px; margin-top:12px; display:flex; gap:8px; flex-wrap:wrap; align-items:center; background:#f5f3ff; border:1px solid #ddd6fe">
<b style="color:#6d28d9">FILTRER :</b>
<a href="/appels-offre" style="background:{% if not filtre %}#7c3aed{% else %}white{% endif %}; color:{% if not filtre %}white{% else %}#6d28d9{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">Tout ({{ total }})</a>
<a href="/appels-offre?filtre=Valide" style="background:{% if filtre=='Valide' %}#16a34a{% else %}white{% endif %}; color:{% if filtre=='Valide' %}white{% else %}#166534{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">✅ Valides ({{ nb_valides }})</a>
<a href="/appels-offre?filtre=Expire" style="background:{% if filtre=='Expire' %}#dc2626{% else %}white{% endif %}; color:{% if filtre=='Expire' %}white{% else %}#991b1b{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">🔴 Expirés ({{ nb_expires }})</a>
<a href="/appels-offre?filtre=Attribue" style="background:{% if filtre=='Attribue' %}#0d47a1{% else %}white{% endif %}; color:{% if filtre=='Attribue' %}white{% else %}#0d47a1{% endif %}; padding:8px 14px; border-radius:100px; text-decoration:none; font-weight:700">🔵 Attribués</a>
</div>
<form method="GET" action="/appels-offre" class="search no-print" style="margin-top:12px"><input name="q" value="{{ q }}" placeholder="🔍 Rechercher titre, numéro, catégorie, base vie..."><button class="btn-search">Rechercher</button></form>
<table><tr><th>Appel d'Offre</th><th>Catégorie</th><th>Base Vie</th><th>Publication → Limite</th><th>Budget</th><th>Statut Délai</th><th class="no-print"></th></tr>
{% for a in appels %}
{% set exp = is_expire(a[6], a[10]) %}
{% set st = statut_appel(a[6], a[10]) %}
<tr class="{% if 'EXPIRÉ' in st %}expire{% elif 'VALIDE' in st %}valide{% endif %}">
<td><div><b>{{ a[1] }}</b><br><small style="color:#666">🔢 {{ a[2] or '-' }}</small><br><small style="color:#666">{{ a[8][:80] }}</small></div></td>
<td><span class="pill-purple">{{ a[3] }}</span></td><td><span class="pill">{{ a[4] }}</span></td>
<td><b>{{ a[5] }}</b> → <b style="color:{% if exp %}#dc2626{% else %}#16a34a{% endif %}">{{ a[6] }}</b></td>
<td><b>{{ a[7] or '-' }}</b></td>
<td>{% if 'EXPIRÉ' in st %}<span class="badge-expire">{{ st }}</span>{% elif 'VALIDE' in st %}<span class="badge-valide">{{ st }}</span>{% elif 'ATTRIBU' in st %}<span class="pill-blue">🔵 ATTRIBUÉ</span>{% else %}<span class="pill">⚫ ANNULÉ</span>{% endif %}</td>
<td class="no-print" style="min-width:200px">
<a href="/apercu/appels-offre/{{ a[0] }}" target="_blank" class="btn-mini btn-print">👁️ Aperçu</a><br>
<div style="margin-top:6px; display:flex; gap:6px; flex-wrap:wrap">
{% if 'EXPIRÉ' not in st and 'ATTRIBU' not in st %}<a href="/appels-offre/attribuer/{{ a[0] }}" class="btn-mini btn-doc">🔵 Attribuer</a>{% endif %}
{% if 'ANNUL' not in st %}<a href="/appels-offre/annuler/{{ a[0] }}" class="btn-mini btn-del">⚫ Annuler</a>{% endif %}
{% if a[9] %}<a href="/uploads/{{ a[9] }}" target="_blank" class="btn-mini btn-doc">📁 Dossier</a>{% endif %}
<a href="/appels-offre/modifier/{{ a[0] }}" class="btn-mini btn-edit">✏️ Prolonger / Modifier</a>
<a href="/appels-offre/supprimer/{{ a[0] }}" onclick="return confirm('Supprimer cet appel d\\'offre ?')" class="btn-mini btn-del">🗑️</a>
</div></td></tr>
{% endfor %}</table>
{% if total==0 %}<p style="text-align:center; color:#888; padding:20px">Aucun appel d'offre. Crée le premier ci-dessus. 👆</p>{% endif %}
</div></div></body></html>
'''
PAGE_MODIFIER_APPEL = '''
<!DOCTYPE html><html><head><meta charset="utf-8">''' + STYLE + '''</head><body>
<div class="topbar"><div class="logo">CRCC<span>14</span></div><a href="/appels-offre" style="color:#90caf9; text-decoration:none">← Retour</a></div>
<div class="container"><a href="/appels-offre" class="btn-retour">← Retour</a><br><br>
<div class="card" style="max-width:700px; margin:0 auto; border:2px solid #7c3aed"><h3>✏️ Modifier / Prolonger : {{ a[1] }}</h3><p style="color:#666; font-size:13px">Pour prolonger un appel <b style="color:#dc2626">EXPIRÉ</b> → change juste la <b>Date Limite</b> à une date future. Il redeviendra <b style="color:#16a34a">✅ VALIDE en vert</b> automatiquement.</p>
<form method="POST" enctype="multipart/form-data">
<label>TITRE *</label><input name="titre" value="{{ a[1] }}" required><br><br>
<label>NUMÉRO</label><input name="numero" value="{{ a[2] or '' }}"><br><br>
<label>CATÉGORIE</label><select name="categorie"><option {% if a[3]=='Travaux / Construction' %}selected{% endif %}>Travaux / Construction</option><option {% if a[3]=='Fourniture de Matériaux' %}selected{% endif %}>Fourniture de Matériaux</option><option {% if a[3]=='Location de Matériel / Engins' %}selected{% endif %}>Location de Matériel / Engins</option><option {% if a[3]=='Transport / Logistique' %}selected{% endif %}>Transport / Logistique</option><option {% if a[3]=='Prestation de Service' %}selected{% endif %}>Prestation de Service</option><option {% if a[3]=='Recrutement / Main d'œuvre' %}selected{% endif %}>Recrutement / Main d'œuvre</option><option {% if a[3]=='Autre' %}selected{% endif %}>Autre</option></select><br><br>
<label>BASE VIE</label><select name="base_vie"><option {% if a[4]=='Feredou' %}selected{% endif %}>Feredou</option><option {% if a[4]=='Kiridou' %}selected{% endif %}>Kiridou</option><option {% if a[4]=='Dubreka' %}selected{% endif %}>Dubreka</option><option {% if a[4]=='Boffa' %}selected{% endif %}>Boffa</option><option {% if a[4]=='Dobhali' %}selected{% endif %}>Dobhali</option><option {% if a[4]=='Kourakoto' %}selected{% endif %}>Kourakoto</option><option {% if a[4]=='Conakry' %}selected{% endif %}>Conakry</option><option {% if a[4]=='Toutes les Base Vies' %}selected{% endif %}>Toutes les Base Vies</option></select><br><br>
<label>DATE DE PUBLICATION</label><input name="date_publication" type="date" value="{{ a[5] }}" required><br><br>
<label style="color:#dc2626">⏰ DATE LIMITE — Change pour prolonger</label><input name="date_limite" type="date" value="{{ a[6] }}" required style="border-color:#dc2626; background:#fef2f2"><br><br>
<label>BUDGET</label><input name="budget" value="{{ a[7] or '' }}"><br><br>
<label>DESCRIPTION</label><textarea name="description" rows="5" required>{{ a[8] }}</textarea><br><br>
<label>📁 NOUVEAU DOSSIER (optionnel)</label><input type="file" name="dossier"><br><br>
<div style="display:flex; gap:10px"><a href="/appels-offre" style="flex:1; text-align:center; background:#f0f0f0; color:#333; padding:14px; border-radius:12px; text-decoration:none; font-weight:800">Annuler</a><button style="flex:1; background:#7c3aed; color:white; border:none; padding:14px; border-radius:12px; font-weight:800; cursor:pointer">✅ Enregistrer / Prolonger</button></div>
</form></div></div></body></html>
'''
PAGE_APERCU_APPEL_ONE = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><title>Aperçu - Appel d'Offre - {{ a[1] }}</title><style>
''' + PRINT_PORTRAIT + '''
body{font-family:Arial; margin:0; background:#eef3fb} .fiche{max-width:750px; margin:20px auto; background:white; padding:16px 20px; border:2px solid #000}
.header{text-align:center; border-bottom:3px solid #7c3aed; padding-bottom:6px} .header h1{margin:0; text-align:center; font-size:24px; color:#0d47a1} .header h1 span{color:#7c3aed} .header p{margin:2px 0; font-size:11px}
.titre{text-align:center; background:#7c3aed; color:white; padding:8px; font-size:16px; font-weight:bold; margin:10px 0}
table{width:100%; border-collapse:collapse} td{padding:7px 10px; border:1px solid #000; font-size:12.5px} td:first-child{font-weight:bold; background:#f5f3ff; width:32%}
.valide-box{background:#dcfce7; border:2px solid #16a34a; padding:10px; text-align:center; margin:10px 0; font-weight:bold; color:#166534; font-size:14px}
.expire-box{background:#fee2e2; border:2px solid #dc2626; padding:10px; text-align:center; margin:10px 0; font-weight:bold; color:#991b1b; font-size:14px}
.desc{border:1px solid #000; padding:12px; margin:10px 0; font-size:13px; white-space:pre-wrap; min-height:80px}
.sign{margin-top:20px; display:flex; justify-content:space-between} .sign div{border-top:1px solid #000; padding-top:4px; width:40%; text-align:center; font-size:12px}
.barre{background:#7c3aed; color:white; padding:12px 18px; border-radius:12px; margin:0 auto 12px auto; max-width:750px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px}.filigrane{position:absolute; top:50%; left:50%; transform:translate(-50%,-50%); opacity:0.10; z-index:0; pointer-events:none;}.filigrane{position:absolute; top:50%; left:50%; transform:translate(-50%,-50%); opacity:0.10; z-index:0; pointer-events:none;}
.filigrane img{width:420px;}
.fiche{position:relative;}
</style></head><body>
<div class="no-print barre"><div><b>👁️ APERÇU — APPEL D'OFFRE — PORTRAIT — 1 FEUILLE</b><br><small style="color:#ddd6fe">Vérifie, puis Imprimer.</small></div><div style="display:flex; gap:10px"><a href="/appels-offre" style="background:white; color:#6d28d9; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800">← Retour</a><button onclick="window.print()" style="background:white; color:#6d28d9; padding:10px 20px; border-radius:100px; border:none; cursor:pointer; font-weight:800">🖨️ Imprimer — 1 Feuille</button></div></div>
<div class="fiche"><div class="filigrane"><img src="https://raw.githubusercontent.com/CRCC14-CLUB/CRCC14/main/logo.png.jpeg"></div><div class="header"><h1>CRCC<span>14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司CRCC14</div><p>Conakry - Guinée</p></div>
<div class="titre">📢 APPEL D'OFFRE</div>
<table><tr><td>Titre :</td><td><b>{{ a[1] }}</b></td></tr><tr><td>Numéro :</td><td><b>{{ a[2] or '-' }}</b></td></tr><tr><td>Catégorie :</td><td>{{ a[3] }}</td></tr><tr><td>Base Vie / Lieu :</td><td><b>{{ a[4] }}</b></td></tr><tr><td>Date de Publication :</td><td>{{ a[5] }}</td></tr><tr><td>Date Limite :</td><td><b>{{ a[6] }}</b></td></tr><tr><td>Budget :</td><td><b>{{ a[7] or '-' }}</b></td></tr></table>
{% if 'EXPIRÉ' in statut %}<div class="expire-box">🔴 {{ statut }}</div>{% elif 'VALIDE' in statut %}<div class="valide-box">✅ {{ statut }}</div>{% else %}<div class="valide-box">{{ statut }}</div>{% endif %}
<p><b>Description :</b></p><div class="desc">{{ a[8] }}</div>
<div class="sign"><div>Signature — Direction<br><br>Cachet CRCC14</div><div>Signature — Soumissionnaire<br><br>Nom / Cachet</div></div>
<div class="no-print" style="text-align:center; margin-top:14px"><button onclick="window.print()" style="background:#7c3aed; color:white; border:none; padding:10px 26px; border-radius:100px; cursor:pointer; font-weight:800">🖨️ Imprimer — 1 Feuille</button></div>
</div></body></html>
'''
PAGE_APERCU_EMPLOYES = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><title>Aperçu Employés</title><style>
''' + PRINT_PAYSAGE + '''
body{font-family:Arial; margin:0; background:#eef3fb} .fiche{max-width:1050px; margin:20px auto; background:white; padding:16px 20px; border:2px solid #0d47a1}
.header{text-align:center; border-bottom:3px solid #0d47a1} .header h1{margin:0; color:#0d47a1; font-size:24px} .titre{text-align:center; background:#0d47a1; color:white; padding:8px; font-size:15px; font-weight:bold; margin:10px 0}
table{width:100%; border-collapse:collapse} th{background:#0d47a1; color:white; padding:7px; font-size:11.5px; text-align:left} td{padding:7px; border-bottom:1px solid #ddd; font-size:12.5px}
.barre{background:#0d47a1; color:white; padding:12px 18px; border-radius:12px; margin:0 auto 12px auto; max-width:1050px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px}
</style></head><body>
<div class="no-print barre"><div><b>👁️ APERÇU — LISTE EMPLOYÉS — PAYSAGE</b></div><div style="display:flex; gap:10px"><a href="/" style="background:white; color:#0d47a1; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800">← Retour</a><button onclick="window.print()" style="background:white; color:#0d47a1; padding:10px 20px; border-radius:100px; border:none; cursor:pointer; font-weight:800">🖨️ Imprimer</button></div></div>
<div class="fiche"><div class="header"><h1>CRCC<span>14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Conakry - Guinée</p></div>
<div class="titre">LISTE EMPLOYÉS — {{ total }} — ✅ {{ nb_actifs }} Actifs • 🔴 {{ nb_licencies }} Licenciés</div>
<table><tr><th>N°</th><th>Nom</th><th>Fonction</th><th>Matricule</th><th>Base Vie</th><th>Téléphone</th><th>Salaire</th><th>Statut</th></tr>
{% for e in employes %}
{% set nom_complet = e[1] + ' ' + e[2] %}
<tr>
<td>{% if e[7] %}<img src="/uploads/{{ e[7] }}" class="avatar">{% endif %} {{ nom_complet }}</td>
<td>{{ e[3] }}</td>
<td>{{ e[9] or '-' }}</td>
<td>{{ e[6] or '-' }}</td>
<td>{{ e[4] or '-' }}</td>
<td>{{ e[5] or '-' }}</td>
<td>{% if e[8] %}<a href="/uploads/{{ e[8] }}" target="_blank">Dossier</a>{% endif %}</td>
</tr>
{% endfor %}'''
PAGE_RECRUTS = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">''' + STYLE + '''</head><body>
<div class="topbar no-print"><div class="logo">CRCC<span>14</span></div><a href="/logout" style="color:#90caf9; text-decoration:none; font-weight:700">Déconnexion</a></div>
''' + NAV + '''
<div class="container"><a href="/" class="btn-retour no-print">← Retour</a><br class="no-print"><br class="no-print">
<div class="hero no-print" style="background:linear-gradient(120deg,#166534,#16a34a,#4ade80)"><div><h1>🆕 Recruts<div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div></div><div style="background:white; color:#166534; padding:8px 14px; border-radius:100px; font-weight:800">{{ total }} Recruts</div></div><br class="no-print">
<div class="card no-print"><h3>➕ Nouveau Recrut</h3><form method="POST" action="/recruts/ajouter" enctype="multipart/form-data"><div class="grid">
<div><label>NOM *</label><input name="nom" required></div><div><label>PRÉNOM *</label><input name="prenom" required></div><div><label>TÉLÉPHONE *</label><input name="telephone" required></div><div><label>POSTE *</label><input name="poste_souhaite" required></div>
<div><label>BASE VIE</label><select name="base_vie"><option>Feredou</option><option>Kiridou</option><option>Dubreka</option><option>Boffa</option><option>Dobhali</option><option>Kourakoto</option><option selected>Conakry</option></select></div><div><label>SALAIRE</label><input name="salaire_souhaite" type="number"></div>
<div><label>DATE</label><input name="date_recrutement" type="date" value="{{ today }}"></div><div><label>STATUT</label><select name="statut"><option>🟠 En Attente</option><option>✅ Embauché</option><option>🔴 Rejeté</option></select></div>
<div><label>PHOTO</label><input type="file" name="photo"></div><div><label>DOSSIER</label><input type="file" name="dossier"></div><div class="grid-full"><label>OBSERVATION</label><textarea name="observations" rows="3"></textarea></div><div class="grid-full"><button class="btn-main" style="background:#16a34a">+ Enregistrer</button></div></div></form></div>
<div class="card"><h3>🆕 Tous les Recruts ({{ total }})</h3><table><tr><th>Recrut</th><th>Poste</th><th>Base Vie</th><th>Salaire</th><th>Date</th><th>Statut</th><th class="no-print"></th></tr>
{% for r in recruts %}<tr><td><b>{{ r[1] }} {{ r[2] }}</b></td><td>{{ r[4] }}</td><td>{{ r[5] }}</td><td>{{ r[6] or '-' }}</td><td>{{ r[7] }}</td><td>{{ r[8] }}</td><td class="no-print">{% if 'Embauch' not in r[8] %}<a href="/recruts/embaucher/{{ r[0] }}" class="btn-mini btn-embaucher">✅ Embaucher</a>{% endif %} <a href="/recruts/supprimer/{{ r[0] }}" class="btn-mini btn-del">🗑️</a></td></tr>{% endfor %}</table></div></div></body></html>
'''
PAGE_BLOC_NOTE = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">''' + STYLE + '''</head><body>
<div class="topbar no-print"><div class="logo">CRCC<span>14</span></div><a href="/logout" style="color:#90caf9; text-decoration:none; font-weight:700">Déconnexion</a></div>
''' + NAV + '''
<div class="container"><a href="/" class="btn-retour no-print">← Retour</a><br class="no-print"><br class="no-print">
<div class="hero no-print" style="background:linear-gradient(120deg,#854d0e,#eab308,#fde68a); color:#422006"><div><h1>📝 Bloc-Note<div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div></div><div style="background:white; color:#854d0e; padding:8px 14px; border-radius:100px; font-weight:800">{{ total }} Notes</div></div><br class="no-print">
<div class="card no-print"><h3>✏️ Écrire une Note</h3><form method="POST" action="/bloc-note/ajouter"><div class="grid">
<div class="grid-full"><label>QUI ÉCRIT ?</label><select id="select_emp_note" onchange="remplirNote()"><option value="">-- Anonyme --</option>{% for emp in employes %}<option value="{{ emp[1] }} {{ emp[2] }}" data-tel="{{ emp[4] }}" data-base="{{ emp[6] }}">{{ emp[1] }} {{ emp[2] }} ({{ emp[6] }})</option>{% endfor %}</select></div>
<div><label>NOM</label><input name="nom_prenom" id="note_nom"></div><div><label>TÉLÉPHONE</label><input name="telephone" id="note_tel"></div>
<div><label>BASE VIE</label><select name="base_vie" id="base_vie_note"><option>Feredou</option><option>Kiridou</option><option>Dubreka</option><option>Boffa</option><option>Dobhali</option><option>Kourakoto</option><option selected>Conakry</option></select></div>
<div><label>TYPE</label><select name="type_note"><option>💡 Suggestion</option><option>🔴 Critique</option><option>⚠️ Plainte</option><option>👏 Félicitation</option><option>❓ Question</option><option>📝 Remarque</option></select></div>
<div class="grid-full"><label>TITRE *</label><input name="titre" required></div><div class="grid-full"><label>MESSAGE *</label><textarea name="message" rows="5" required></textarea></div><div class="grid-full"><button class="btn-main" style="background:#ca8a04">+ Enregistrer</button></div></div></form></div>
<script>function remplirNote(){var sel=document.getElementById('select_emp_note');var opt=sel.options[sel.selectedIndex];if(sel.value!=''){document.getElementById('note_nom').value=sel.value;document.getElementById('note_tel').value=opt.getAttribute('data-tel')||'';document.getElementById('base_vie_note').value=opt.getAttribute('data-base')||'Conakry';}}</script>
<div class="card"><h3>📝 Toutes les Notes ({{ total }})</h3>{% for n in notes %}<div class="note-card"><b>{{ n[5] }}</b> — {{ n[4] }} • {{ n[1] }} • {{ n[3] }} • {{ n[7] }} • {{ n[8] }}<p>{{ n[6] }}</p>{% if n[9] %}<div style="background:white; padding:10px; border-radius:8px"><b>Réponse :</b> {{ n[9] }}</div>{% endif %}<div class="no-print" style="margin-top:10px; display:flex; gap:8px"><form method="POST" action="/bloc-note/repondre/{{ n[0] }}" style="display:flex; gap:8px; flex:1"><input name="reponse" value="{{ n[9] or '' }}" placeholder="Réponse..." style="flex:1"><button style="background:#0d47a1; color:white; border:none; padding:10px 16px; border-radius:10px; font-weight:700">💬 Répondre</button></form><a href="/bloc-note/statut/{{ n[0] }}/Résolu" class="btn-mini btn-embaucher">✅ Résolu</a><a href="/bloc-note/supprimer/{{ n[0] }}" class="btn-mini btn-del">🗑️</a></div></div>{% endfor %}</div></div></body></html>
'''
PAGE_PERMISSIONS = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">''' + STYLE + '''</head><body>
<div class="topbar no-print"><div class="logo">CRCC<span>14</span></div><a href="/logout" style="color:#90caf9; text-decoration:none; font-weight:700">Déconnexion</a></div>
''' + NAV + '''
<div class="container"><a href="/" class="btn-retour no-print">← Retour</a><br class="no-print"><br class="no-print">
<div class="hero no-print"><div><h1>📋 Permission<div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div></div><div style="background:white; color:#0d47a1; padding:8px 14px; border-radius:100px; font-weight:800">{{ total }} Fiches</div></div><br class="no-print">
<div class="card no-print"><h3>➕ Créer une Fiche</h3><form method="POST" action="/permissions/ajouter"><div class="grid">
<div class="grid-full"><label>EMPLOYÉ</label><select id="select_emp" onchange="remplirEmploye()"><option value="">-- Choisis --</option>{% for emp in employes %}<option value="{{ emp[1] }} {{ emp[2] }}" data-tel="{{ emp[4] }}" data-fonction="{{ emp[3] }}">{{ emp[1] }} {{ emp[2] }} ({{ emp[6] }})</option>{% endfor %}<option value="manuel">✏️ Autre...</option></select></div>
<div><label>NOM *</label><input name="nom_prenom" id="nom_prenom" required></div><div><label>TÉLÉPHONE *</label><input name="telephone" id="telephone" required></div>
<div><label>FONCTION *</label><input name="fonction" id="fonction" required></div><div><label>MOTIF *</label><select name="motif"><option>Congé Annuel</option><option>Maladie</option><option>Décès Famille</option><option>Mariage</option><option>Naissance</option><option>Affaire Personnelle</option><option>Autre</option></select></div>
<div><label>DATE DÉPART *</label><input name="date_depart" id="date_depart" type="date" required onchange="calculJours()"></div><div><label>DATE ARRIVÉE *</label><input name="date_arrivee" id="date_arrivee" type="date" required onchange="calculJours()"></div>
<div class="grid-full" style="background:#e3f2fd; padding:16px; border-radius:14px; text-align:center; border:2px solid #1976d2"><label>NOMBRE DE JOURS — AUTO</label><input name="nb_jours" id="nb_jours" readonly placeholder="Choisis les 2 dates..." style="background:white; font-weight:800; font-size:22px; text-align:center; color:#0d47a1; margin-top:8px"><div id="detail_jours">Formule : (Arrivée - Départ) + 1 jour</div></div>
<div><label>SIGNATURE</label><input name="signature"></div><div class="grid-full"><label>OBSERVATION</label><textarea name="observations" rows="3"></textarea></div><div class="grid-full"><button class="btn-main">+ Créer</button></div></div></form></div>
<script>
function remplirEmploye(){var sel=document.getElementById('select_emp');var opt=sel.options[sel.selectedIndex];if(sel.value=='manuel'){document.getElementById('nom_prenom').value='';document.getElementById('telephone').value='';document.getElementById('fonction').value='';}else if(sel.value!=''){document.getElementById('nom_prenom').value=sel.value;document.getElementById('telephone').value=opt.getAttribute('data-tel')||'';document.getElementById('fonction').value=opt.getAttribute('data-fonction')||'';}}
function calculJours(){var d1=document.getElementById('date_depart').value;var d2=document.getElementById('date_arrivee').value;var champ=document.getElementById('nb_jours');var detail=document.getElementById('detail_jours');if(d1&&d2){var diff=Math.round((new Date(d2)-new Date(d1))/(1000*60*60*24))+1;if(diff<0){champ.value='⚠️ Arrivée avant Départ !';}else if(diff==1){champ.value='1 jour';detail.innerHTML='Du '+d1+' au '+d2+' = 1 seul jour';}else{champ.value=diff+' jours';detail.innerHTML='Du '+d1+' au '+d2+' = '+diff+' jours';}}}
</script>
<div class="card"><h3>📋 Toutes les Fiches ({{ total }})</h3><table><tr><th>Nom</th><th>Fonction</th><th>Départ → Arrivée</th><th>Jours</th><th>Retour Réel</th><th>Statut</th><th class="no-print"></th></tr>
{% for p in perms %}<tr><td><b>{{ p[1] }}</b></td><td>{{ p[3] }}</td><td>{{ p[4] }} → <b>{{ p[5] }}</b></td><td><span class="pill-blue">{{ p[7] }}</span></td>
<td>{% if p[10] %}<b>{{ p[10] }}</b>{% else %}<form method="POST" action="/permissions/retour/{{ p[0] }}"><input type="date" name="date_retour_reel" required style="width:auto; padding:6px"><button class="btn-mini btn-retour-reel">✅ Enregistrer retour</button></form>{% endif %}</td>
<td>{% if 'N' in p[11] %}<span class="pill-red">{{ p[11] }}</span>{% else %}<span class="pill-green">{{ p[11] }}</span>{% endif %}</td>
<td class="no-print"><a href="/apercu/permissions/{{ p[0] }}" target="_blank" class="btn-mini btn-print">👁️ Aperçu</a> <a href="/permissions/supprimer/{{ p[0] }}" class="btn-mini btn-del">🗑️</a></td></tr>{% endfor %}</table></div></div></body></html>
'''
PAGE_APERCU_PERM = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><title>Aperçu Permission</title><style>
''' + PRINT_PORTRAIT + '''
body{font-family:Arial; margin:0; background:#eef3fb} .fiche{max-width:750px; margin:20px auto; background:white; padding:16px 20px; border:2px solid #000}
.header{text-align:center; border-bottom:3px solid #0d47a1} .header h1{margin:0; font-size:24px; color:#0d47a1} .titre{text-align:center; background:#0d47a1; color:white; padding:8px; font-size:16px; font-weight:bold; margin:10px 0}
table{width:100%; border-collapse:collapse} td{padding:7px 10px; border:1px solid #000; font-size:12.5px} td:first-child{font-weight:bold; background:#e3f2fd; width:38%}
.sign{margin-top:20px; display:flex; justify-content:space-between} .sign div{border-top:1px solid #000; padding-top:4px; width:40%; text-align:center; font-size:12px}
.barre{background:#0d47a1; color:white; padding:12px 18px; border-radius:12px; margin:0 auto 12px auto; max-width:750px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px}
</style></head><body>
<div class="no-print barre"><div><b>👁️ APERÇU — PERMISSION — 1 FEUILLE</b></div><div style="display:flex; gap:10px"><a href="/permissions" style="background:white; color:#0d47a1; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800">← Retour</a><button onclick="window.print()" style="background:white; color:#0d47a1; padding:10px 20px; border-radius:100px; border:none; cursor:pointer; font-weight:800">🖨️ Imprimer</button></div></div>
<div class="fiche"><div class="header"><h1>CRCC<span>14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Conakry</p></div><div class="titre">FICHE DE PERMISSION</div>
<table><tr><td>Nom :</td><td><b>{{ p[1] }}</b></td></tr><tr><td>Téléphone :</td><td>{{ p[2] }}</td></tr><tr><td>Fonction :</td><td>{{ p[3] }}</td></tr><tr><td>Départ :</td><td><b>{{ p[4] }}</b></td></tr><tr><td>Arrivée :</td><td><b>{{ p[5] }}</b></td></tr><tr><td>Retour Réel :</td><td><b>{{ p[10] or 'Pas encore revenu' }}</b></td></tr><tr><td>Motif :</td><td>{{ p[6] }}</td></tr><tr><td>Observation :</td><td>{{ p[8] }}</td></tr></table>
<p style="text-align:center; background:#e3f2fd; padding:8px"><b>JOURS : {{ p[7] }}</b></p><p style="text-align:center">{{ p[11] }}</p>
<div class="sign"><div>Signature Employé<br><br><b>{{ p[1] }}</b></div><div>Signature Direction<br><br><b>{{ p[9] }}</b><br>Cachet CRCC14</div></div></div></body></html>
'''
PAGE_AVERT = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">''' + STYLE + '''</head><body>
<div class="topbar no-print"><div class="logo">CRCC<span>14</span></div><a href="/logout" style="color:#90caf9; text-decoration:none; font-weight:700">Déconnexion</a></div>
''' + NAV + '''
<div class="container"><a href="/" class="btn-retour no-print">← Retour</a><br class="no-print"><br class="no-print">
<div class="hero no-print"><div><h1>⚠️ Avertissement<div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div></div><div style="background:white; color:#0d47a1; padding:8px 14px; border-radius:100px; font-weight:800">{{ total }} Avertissements</div></div><br class="no-print">
<div class="card no-print"><h3>➕ Créer un Avertissement</h3><form method="POST" action="/avertissements/ajouter"><div class="grid">
<div class="grid-full"><label>EMPLOYÉ</label><select id="select_emp_av" onchange="remplirAv()"><option value="">-- Choisis --</option>{% for emp in employes %}<option value="{{ emp[1] }} {{ emp[2] }}" data-tel="{{ emp[4] }}" data-fonction="{{ emp[3] }}">{{ emp[1] }} {{ emp[2] }} ({{ emp[6] }})</option>{% endfor %}<option value="manuel">✏️ Autre...</option></select></div>
<div><label>NOM *</label><input name="nom_prenom" id="av_nom" required></div><div><label>TÉLÉPHONE *</label><input name="telephone" id="av_tel" required></div>
<div><label>FONCTION *</label><input name="fonction" id="av_fonc" required></div><div><label>DATE *</label><input name="date_avert" type="date" required></div>
<div><label>MOTIF *</label><select name="motif"><option>Retard répété</option><option>Absence non justifiée</option><option>Non-respect des consignes de sécurité</option><option>Mauvaise conduite</option><option>Refus de travail</option><option>Manquement au règlement</option><option>Autre</option></select></div>
<div><label>GRAVITÉ</label><select name="gravite"><option>⚠️ Avertissement Verbal</option><option>🟡 Avertissement Écrit - 1ère fois</option><option>🟠 Avertissement Écrit - 2ème fois</option><option>🔴 Dernier Avertissement avant Sanction</option></select></div>
<div><label>SIGNATURE</label><input name="signature"></div><div class="grid-full"><label>OBSERVATION *</label><textarea name="observations" rows="4" required></textarea></div><div class="grid-full"><button class="btn-main">+ Créer</button></div></div></form></div>
<script>function remplirAv(){var sel=document.getElementById('select_emp_av');var opt=sel.options[sel.selectedIndex];if(sel.value=='manuel'){document.getElementById('av_nom').value='';document.getElementById('av_tel').value='';document.getElementById('av_fonc').value='';}else if(sel.value!=''){document.getElementById('av_nom').value=sel.value;document.getElementById('av_tel').value=opt.getAttribute('data-tel')||'';document.getElementById('av_fonc').value=opt.getAttribute('data-fonction')||'';}}</script>
<div class="card"><h3>⚠️ Toutes les Fiches ({{ total }})</h3><table><tr><th>Nom</th><th>Téléphone</th><th>Fonction</th><th>Date</th><th>Motif</th><th>Gravité</th><th>Total</th><th class="no-print"></th></tr>
{% for a in avertissements %}{% set nb = nb_par_nom.get(a[1], 0) %}<tr><td><b>{{ a[1] }}</b></td><td>{{ a[2] }}</td><td>{{ a[3] }}</td><td>{{ a[4] }}</td><td>{{ a[5] }}</td><td><span class="pill-red">{{ a[6] }}</span></td><td><span class="pill-red">⚠️ {{ nb }}</span></td><td class="no-print"><a href="/apercu/avertissements/{{ a[0] }}" target="_blank" class="btn-mini btn-print">👁️ Aperçu</a> <a href="/avertissements/supprimer/{{ a[0] }}" class="btn-mini btn-del">🗑️</a></td></tr>{% endfor %}</table></div></div></body></html>
'''
PAGE_APERCU_AVERT = '''
<!DOCTYPE html><html><head><meta charset="utf-8"><title>Aperçu Avertissement</title><style>
''' + PRINT_PORTRAIT + '''
body{font-family:Arial; margin:0; background:#eef3fb} .fiche{max-width:750px; margin:20px auto; background:white; padding:16px 20px; border:2px solid #000}
.header{text-align:center; border-bottom:3px solid #0d47a1} .header h1{margin:0; font-size:24px; color:#0d47a1} .titre{text-align:center; background:#0d47a1; color:white; padding:8px; font-size:16px; font-weight:bold; margin:10px 0}
table{width:100%; border-collapse:collapse} td{padding:7px 10px; border:1px solid #000; font-size:12.5px} td:first-child{font-weight:bold; background:#e3f2fd; width:38%}
.sign{margin-top:20px; display:flex; justify-content:space-between} .sign div{border-top:1px solid #000; padding-top:4px; width:40%; text-align:center; font-size:12px}
.barre{background:#0d47a1; color:white; padding:12px 18px; border-radius:12px; margin:0 auto 12px auto; max-width:750px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px}
</style></head><body>
<div class="no-print barre"><div><b>👁️ APERÇU — AVERTISSEMENT — 1 FEUILLE</b></div><div style="display:flex; gap:10px"><a href="/avertissements" style="background:white; color:#0d47a1; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800">← Retour</a><button onclick="window.print()" style="background:white; color:#0d47a1; padding:10px 20px; border-radius:100px; border:none; cursor:pointer; font-weight:800">🖨️ Imprimer</button></div></div>
<div class="fiche"><div class="header"><h1>CRCC<span>14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Conakry</p></div><div class="titre">⚠️ FICHE D'AVERTISSEMENT</div>
<table><tr><td>Nom :</td><td><b>{{ a[1] }}</b></td></tr><tr><td>Téléphone :</td><td>{{ a[2] }}</td></tr><tr><td>Fonction :</td><td>{{ a[3] }}</td></tr><tr><td>Date :</td><td><b>{{ a[4] }}</b></td></tr><tr><td>Motif :</td><td>{{ a[5] }}</td></tr><tr><td>Gravité :</td><td><b>{{ a[6] }}</b></td></tr><tr><td>Observation :</td><td>{{ a[7] }}</td></tr><tr><td>Total :</td><td><b>⚠️ {{ nb_total }}</b></td></tr></table>
<div class="sign"><div>Signature Employé<br><br><b>{{ a[1] }}</b></div><div>Signature Direction<br><br><b>{{ a[8] }}</b><br>Cachet CRCC14</div></div></div></body></html>
'''

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        if request.form.get('password') == PASSWORD:
            session['admin'] = True; return redirect('/')
        return render_template_string(PAGE_LOGIN, error='Mot de passe incorrect')
    return render_template_string(PAGE_LOGIN, error=None)
@app.route('/logout')
def logout():
    session.clear(); return redirect('/login')
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)
@app.route('/')
def index():
    if not is_admin(): return redirect('/login')
    q = request.args.get('q', '').strip()
    base_vie_filtre = request.args.get('base_vie', '').strip()
    filtre_statut = request.args.get('statut', '').strip()
    conn = sqlite3.connect('employes.db')
    counts_rows = conn.execute("SELECT base_vie, COUNT(*) FROM employes GROUP BY base_vie").fetchall()
    counts = {r[0]: r[1] for r in counts_rows}
    total_all = conn.execute("SELECT COUNT(*) FROM employes").fetchone()[0]
    all_emp = conn.execute("SELECT * FROM employes").fetchall()
    nb_licencies_all = sum(1 for e in all_emp if is_licencie(e))
    nb_actifs_all = total_all - nb_licencies_all
    autres_bases = sorted([b for b in counts.keys() if b not in BASES])
    query = "SELECT id, nom, prenom, poste, telephone, salaire, base_vie, photo, dossier, matricule, statut, motif FROM employes WHERE 1=1"; params = []
    if base_vie_filtre:
        query += " AND base_vie = ?"; params.append(base_vie_filtre)
    if filtre_statut == 'Licencié':
        query += " AND statut LIKE ?"; params.append('%Licencié%')
    elif filtre_statut == 'Actif':
        query += " AND (statut IS NULL OR statut='' OR statut LIKE '%Actif%')"
    if q:
        query += " AND (nom LIKE ? OR prenom LIKE ? OR poste LIKE ? OR base_vie LIKE ? OR telephone LIKE ?)"; params.extend(['%'+q+'%']*5)
    employes = conn.execute(query, params).fetchall()
    nb_avert = {r[0]: r[1] for r in conn.execute("SELECT nom_prenom, COUNT(*) FROM avertissements GROUP BY nom_prenom").fetchall()}
    total_avert = sum(nb_avert.values())
    total_appels = conn.execute("SELECT COUNT(*) FROM appels_offre").fetchone()[0]
    appels_all = conn.execute("SELECT * FROM appels_offre").fetchall()
    nb_appels_valides = sum(1 for a in appels_all if 'VALIDE' in statut_appel(a[6], a[10]))
    nb_appels_expires = sum(1 for a in appels_all if 'EXPIRÉ' in statut_appel(a[6], a[10]))
    nb_licencies = sum(1 for e in employes if is_licencie(e))
    nb_actifs = len(employes) - nb_licencies
    total_salaire = sum(float(str(e[5] or '0').replace(' ', '').replace(',', '.')) if str(e[5] or '0').strip().lower() not in ('', 'none', 'null') else 0 for e in employes)
    conn.close()
    return render_template_string(PAGE, employes=employes, total=len(employes), total_all=total_all, q=q, base_vie_filtre=base_vie_filtre, filtre_statut=filtre_statut, counts=counts, autres_bases=autres_bases, total_base=len(counts), total_salaire=total_salaire, nb_avert=nb_avert, total_avert=total_avert, total_appels=total_appels, nb_actifs=nb_actifs, nb_licencies=nb_licencies, nb_actifs_all=nb_actifs_all, nb_licencies_all=nb_licencies_all, nb_appels_valides=nb_appels_valides, nb_appels_expires=nb_appels_expires, is_licencie=is_licencie)

# ===== APPEL D'OFFRE =====
@app.route('/appels-offre')
def appels_offre():
    if not is_admin(): return redirect('/login')
    q = request.args.get('q','').strip()
    filtre = request.args.get('filtre','').strip()
    conn = sqlite3.connect('employes.db')
    if q:
        appels = conn.execute("SELECT * FROM appels_offre WHERE titre LIKE ? OR numero LIKE ? OR categorie LIKE ? OR base_vie LIKE ? ORDER BY date_limite ASC", ('%'+q+'%','%'+q+'%','%'+q+'%','%'+q+'%')).fetchall()
    else:
        appels = conn.execute("SELECT * FROM appels_offre ORDER BY date_limite ASC").fetchall()
    # Filtre Valide / Expiré / Attribué
    if filtre == 'Valide':
        appels = [a for a in appels if 'VALIDE' in statut_appel(a[6], a[10])]
    elif filtre == 'Expire':
        appels = [a for a in appels if 'EXPIRÉ' in statut_appel(a[6], a[10])]
    elif filtre == 'Attribue':
        appels = [a for a in appels if 'ATTRIBU' in statut_appel(a[6], a[10])]
    all_appels = conn.execute("SELECT * FROM appels_offre").fetchall()
    nb_valides = sum(1 for a in all_appels if 'VALIDE' in statut_appel(a[6], a[10]))
    nb_expires = sum(1 for a in all_appels if 'EXPIRÉ' in statut_appel(a[6], a[10]))
    conn.close()
    return render_template_string(PAGE_APPELS, appels=appels, total=len(appels), nb_valides=nb_valides, nb_expires=nb_expires, filtre=filtre, q=q, today=date.today().isoformat(), statut_appel=statut_appel, is_expire=is_expire)

@app.route('/appels-offre/ajouter', methods=['POST'])
def appels_ajouter():
    if not is_admin(): return redirect('/login')
    dossier = save_file(request.files.get('dossier'))
    conn = sqlite3.connect('employes.db')
    conn.execute("INSERT INTO appels_offre (titre, numero, categorie, base_vie, date_publication, date_limite, budget, description, dossier, statut_manuel) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (request.form['titre'], request.form.get('numero',''), request.form.get('categorie',''), request.form.get('base_vie','Conakry'), request.form.get('date_publication') or date.today().isoformat(), request.form['date_limite'], request.form.get('budget',''), request.form.get('description',''), dossier, ''))
    conn.commit(); conn.close(); return redirect('/appels-offre')

@app.route('/appels-offre/modifier/<int:id>', methods=['GET','POST'])
def appels_modifier(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db')
    a = conn.execute("SELECT * FROM appels_offre WHERE id=?", (id,)).fetchone()
    if request.method == 'POST':
        dossier = save_file(request.files.get('dossier')) or a[9]
        conn.execute("UPDATE appels_offre SET titre=?, numero=?, categorie=?, base_vie=?, date_publication=?, date_limite=?, budget=?, description=?, dossier=?, statut_manuel='' WHERE id=?",
                     (request.form['titre'], request.form.get('numero',''), request.form.get('categorie',''), request.form.get('base_vie',''), request.form['date_publication'], request.form['date_limite'], request.form.get('budget',''), request.form.get('description',''), dossier, id))
        conn.commit(); conn.close(); return redirect('/appels-offre')
    conn.close()
    return render_template_string(PAGE_MODIFIER_APPEL, a=a)

@app.route('/appels-offre/attribuer/<int:id>')
def appels_attribuer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("UPDATE appels_offre SET statut_manuel='🔵 Attribué' WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/appels-offre')
@app.route('/appels-offre/annuler/<int:id>')
def appels_annuler(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("UPDATE appels_offre SET statut_manuel='⚫ Annulé' WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/appels-offre')
@app.route('/appels-offre/supprimer/<int:id>')
def appels_supprimer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("DELETE FROM appels_offre WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/appels-offre')
@app.route('/apercu/appels-offre/<int:id>')
def apercu_appel_one(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); a = conn.execute("SELECT * FROM appels_offre WHERE id=?", (id,)).fetchone(); conn.close()
    st = statut_appel(a[6], a[10])
    return render_template_string(PAGE_APERCU_APPEL_ONE, a=a, statut=st)
@app.route('/apercu/appels-offre/liste')
def apercu_appels_liste():
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); appels = conn.execute("SELECT * FROM appels_offre ORDER BY date_limite ASC").fetchall(); conn.close()
    html = '''<!DOCTYPE html><html><head><meta charset="utf-8"><style>''' + PRINT_PAYSAGE + '''body{font-family:Arial; background:#eef3fb; margin:0} .fiche{max-width:1050px; margin:20px auto; background:white; padding:16px 20px; border:2px solid #7c3aed} .header{text-align:center; border-bottom:3px solid #7c3aed} .header h1{color:#0d47a1; margin:0; font-size:24px} .header h1 span{color:#7c3aed} .titre{background:#7c3aed; color:white; padding:8px; text-align:center; font-weight:bold; margin:10px 0} table{width:100%; border-collapse:collapse} th{background:#7c3aed; color:white; padding:7px; font-size:11px; text-align:left} td{padding:7px; border-bottom:1px solid #ddd; font-size:12px} .barre{background:#7c3aed; color:white; padding:12px 18px; border-radius:12px; margin:0 auto 12px auto; max-width:1050px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px}</style></head><body><div class="no-print barre"><div><b>👁️ APERÇU — LISTE APPELS D'OFFRE — PAYSAGE — Vert = Valide, Rouge = Expiré</b></div><div style="display:flex; gap:10px"><a href="/appels-offre" style="background:white; color:#6d28d9; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800">← Retour</a><button onclick="window.print()" style="background:white; color:#6d28d9; padding:10px 20px; border-radius:100px; border:none; cursor:pointer; font-weight:800">🖨️ Imprimer</button></div></div><div class="fiche"><div class="header"><h1>CRCC<span>14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Conakry - Guinée</p></div><div class="titre">LISTE DES APPELS D'OFFRE — ''' + str(len(appels)) + '''</div><table><tr><th>N°</th><th>Titre</th><th>Numéro</th><th>Catégorie</th><th>Base Vie</th><th>Publication</th><th>Date Limite</th><th>Budget</th><th>Statut</th></tr>'''
    for i,a in enumerate(appels,1):
        st = statut_appel(a[6], a[10])
        cls = 'expire-print' if 'EXPIRÉ' in st else ('valide-print' if 'VALIDE' in st else '')
        html += f'<tr class="{cls}"><td>{i}</td><td><b>{a[1]}</b></td><td>{a[2]}</td><td>{a[3]}</td><td>{a[4]}</td><td>{a[5]}</td><td><b>{a[6]}</b></td><td>{a[7]}</td><td><b>{st}</b></td></tr>'
    html += '''</table></div></body></html>'''
    return html
@app.route('/apercu/appels-offre')
def apercu_appels_all():
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); appels = conn.execute("SELECT * FROM appels_offre ORDER BY date_limite ASC").fetchall(); conn.close()
    html = '<html><head><meta charset="utf-8"><style>' + PRINT_PORTRAIT + ' body{font-family:Arial; background:#eef3fb} .fiche{max-width:750px; margin:20px auto; background:white; padding:16px 20px; border:2px solid #000} .header{text-align:center} .header h1{color:#0d47a1; font-size:24px; margin:0} .header h1 span{color:#7c3aed} .titre{background:#7c3aed; color:white; padding:8px; text-align:center; font-weight:bold; margin:10px 0} table{width:100%; border-collapse:collapse} td{padding:7px 10px; border:1px solid #000; font-size:12.5px} td:first-child{font-weight:bold; background:#f5f3ff; width:32%} .desc{border:1px solid #000; padding:10px; margin:8px 0; font-size:13px; white-space:pre-wrap} .sign{display:flex; justify-content:space-between; margin-top:18px; font-size:12px} .sign div{border-top:1px solid #000; width:40%; text-align:center} .barre{background:#7c3aed; color:white; padding:12px 18px; border-radius:12px; margin:0 auto 12px auto; max-width:750px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px}</style></head><body><div class="no-print barre"><div><b>👁️ APERÇU — TOUTES LES FICHES APPEL D\'OFFRE — PORTRAIT — 1 FEUILLE / FICHE</b></div><div style="display:flex; gap:10px"><a href="/appels-offre" style="background:white; color:#6d28d9; padding:10px 18px; border-radius:100px; text-decoration:none; font-weight:800">← Retour</a><button onclick="window.print()" style="background:white; color:#6d28d9; padding:10px 20px; border-radius:100px; border:none; cursor:pointer; font-weight:800">🖨️ Imprimer Tout</button></div></div>'
    for a in appels:
        st = statut_appel(a[6], a[10])
        box = f'<div style="background:#fee2e2; border:2px solid #dc2626; padding:8px; text-align:center; font-weight:bold; color:#991b1b">🔴 {st}</div>' if 'EXPIRÉ' in st else f'<div style="background:#dcfce7; border:2px solid #16a34a; padding:8px; text-align:center; font-weight:bold; color:#166534">✅ {st}</div>'
        html += f'<div class="fiche fiche-all"><div class="header"><h1>CRCC<span>14</span><div style="text-align:center; color:white; font-size:14px; margin-top:4px;">中国铁建 - 中铁十四局集团有限公司</div><p>Conakry</p></div><div class="titre">📢 APPEL D\'OFFRE</div><table><tr><td>Titre :</td><td><b>{a[1]}</b></td></tr><tr><td>Numéro :</td><td>{a[2]}</td></tr><tr><td>Catégorie :</td><td>{a[3]}</td></tr><tr><td>Base Vie :</td><td>{a[4]}</td></tr><tr><td>Publication :</td><td>{a[5]}</td></tr><tr><td>Date Limite :</td><td><b>{a[6]}</b></td></tr><tr><td>Budget :</td><td>{a[7]}</td></tr></table>{box}<div class="desc">{a[8]}</div><div class="sign"><div>Signature Direction<br><br>Cachet CRCC14</div><div>Signature Soumissionnaire<br><br>Nom / Cachet</div></div></div>'
    html += '</body></html>'
    return html

# ===== LICENCIER =====
@app.route('/licencier/<int:id>', methods=['GET','POST'])
def licencier(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); e = conn.execute("SELECT * FROM employes WHERE id=?", (id,)).fetchone()
    if request.method == 'POST':
        motif = request.form.get('motif_licenciement',''); detail = request.form.get('motif_detail','').strip()
        motif_complet = motif + (f" — {detail}" if detail else "")
        conn.execute("UPDATE employes SET statut='🔴 Licencié', motif_licenciement=?, date_licenciement=? WHERE id=?", (motif_complet, request.form.get('date_licenciement') or date.today().isoformat(), id)); conn.commit(); conn.close(); return redirect('/')
    conn.close(); return render_template_string(PAGE_LICENCIER, e=e, today=date.today().isoformat())
@app.route('/reintegrer/<int:id>')
def reintegrer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("UPDATE employes SET statut='✅ Actif', motif_licenciement='', date_licenciement='' WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/')
@app.route('/apercu/employes')
def apercu_employes():
    if not is_admin(): return redirect('/login')
    base_vie_filtre = request.args.get('base_vie','').strip(); filtre_statut = request.args.get('statut','').strip()
    conn = sqlite3.connect('employes.db'); query = "SELECT * FROM employes WHERE 1=1"; params = []
    if base_vie_filtre: query += " AND base_vie=?"; params.append(base_vie_filtre)
    if filtre_statut == 'Licencié': query += " AND statut LIKE ?"; params.append('%Licencié%')
    elif filtre_statut == 'Actif': query += " AND (statut IS NULL OR statut='' OR statut LIKE '%Actif%')"
    query += " ORDER BY nom"; employes = conn.execute(query, params).fetchall()
    nb_licencies = sum(1 for e in employes if is_licencie(e)); nb_actifs = len(employes) - nb_licencies; total_salaire = sum(float(str(e[5] or '0').replace(' ', '').replace(',', '.')) if str(e[5] or '0').strip().lower() not in ('', 'none', 'null') else 0 for e in employes); conn.close()
    return render_template_string(PAGE_APERCU_EMPLOYES, employes=employes, total=len(employes), total_salaire=total_salaire, base_vie_filtre=base_vie_filtre, filtre_statut=filtre_statut, nb_actifs=nb_actifs, nb_licencies=nb_licencies, is_licencie=is_licencie)
# ===== BLOC-NOTE =====
@app.route('/bloc-note')
def bloc_note():
    if not is_admin(): return redirect('/login')
    q = request.args.get('q','').strip(); conn = sqlite3.connect('employes.db')
    if q: notes = conn.execute("SELECT * FROM bloc_notes WHERE titre LIKE ? OR message LIKE ? OR nom_prenom LIKE ? ORDER BY id DESC", ('%'+q+'%','%'+q+'%','%'+q+'%')).fetchall()
    else: notes = conn.execute("SELECT * FROM bloc_notes ORDER BY id DESC").fetchall()
    employes = conn.execute("SELECT * FROM employes ORDER BY nom").fetchall(); conn.close()
    return render_template_string(PAGE_BLOC_NOTE, notes=notes, total=len(notes), employes=employes, q=q)
@app.route('/bloc-note/ajouter', methods=['POST'])
def bloc_note_ajouter():
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("INSERT INTO bloc_notes (nom_prenom, telephone, base_vie, type_note, titre, message, date_note, statut, reponse) VALUES (?,?,?,?,?,?,?,?,?)", (request.form.get('nom_prenom','') or 'Anonyme', request.form.get('telephone',''), request.form.get('base_vie','Conakry'), request.form.get('type_note','💡 Suggestion'), request.form.get('titre',''), request.form.get('message',''), date.today().isoformat(), '🆕 Nouveau', '')); conn.commit(); conn.close(); return redirect('/bloc-note')
@app.route('/bloc-note/repondre/<int:id>', methods=['POST'])
def bloc_note_repondre(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("UPDATE bloc_notes SET reponse=?, statut='🔄 En cours' WHERE id=?", (request.form.get('reponse',''), id)); conn.commit(); conn.close(); return redirect('/bloc-note')
@app.route('/bloc-note/statut/<int:id>/<statut>')
def bloc_note_statut(id, statut):
    if not is_admin(): return redirect('/login')
    mapping = {'En cours':'🔄 En cours', 'Résolu':'✅ Résolu', 'Nouveau':'🆕 Nouveau'}
    conn = sqlite3.connect('employes.db'); conn.execute("UPDATE bloc_notes SET statut=? WHERE id=?", (mapping.get(statut,'🆕 Nouveau'), id)); conn.commit(); conn.close(); return redirect('/bloc-note')
@app.route('/bloc-note/supprimer/<int:id>')
def bloc_note_supprimer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("DELETE FROM bloc_notes WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/bloc-note')
# ===== RECRUTS =====
@app.route('/recruts')
def recruts():
    if not is_admin(): return redirect('/login')
    q = request.args.get('q','').strip(); conn = sqlite3.connect('employes.db')
    if q: recruts_list = conn.execute("SELECT * FROM recruts WHERE nom LIKE ? OR prenom LIKE ? OR poste_souhaite LIKE ? ORDER BY id DESC", ('%'+q+'%','%'+q+'%','%'+q+'%')).fetchall()
    else: recruts_list = conn.execute("SELECT * FROM recruts ORDER BY id DESC").fetchall()
    conn.close(); return render_template_string(PAGE_RECRUTS, recruts=recruts_list, total=len(recruts_list), q=q, today=date.today().isoformat())
@app.route('/recruts/ajouter', methods=['POST'])
def recruts_ajouter():
    if not is_admin(): return redirect('/login')
    photo = save_file(request.files.get('photo')); dossier = save_file(request.files.get('dossier')); bv = get_base_vie(request.form)
    if not bv: bv = 'Conakry'
    salaire = request.form.get('salaire_souhaite') or 0
    try: salaire = int(salaire)
    except: salaire = 0
    conn = sqlite3.connect('employes.db'); conn.execute("INSERT INTO recruts (nom, prenom, telephone, poste_souhaite, base_vie, salaire_souhaite, date_recrutement, statut, observations, photo, dossier) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (request.form['nom'], request.form['prenom'], request.form['telephone'], request.form['poste_souhaite'], bv, salaire, request.form.get('date_recrutement') or date.today().isoformat(), request.form.get('statut','🟠 En Attente'), request.form.get('observations',''), photo, dossier))
    if 'Embauché' in request.form.get('statut',''): conn.execute("INSERT INTO employes (nom, prenom, poste, telephone, salaire, base_vie, photo, dossier, matricule, statut) VALUES (?,?,?,?,?,?,?,?,?,?)", (request.form['nom'], request.form['prenom'], request.form['poste_souhaite'], request.form['telephone'], salaire, bv, photo, dossier, '', '✅ Actif'))
    conn.commit(); conn.close(); return redirect('/recruts')
@app.route('/recruts/embaucher/<int:id>')
def recruts_embaucher(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); r = conn.execute("SELECT * FROM recruts WHERE id=?", (id,)).fetchone()
    if r:
        existe = conn.execute("SELECT COUNT(*) FROM employes WHERE nom=? AND prenom=? AND telephone=?", (r[1], r[2], r[3])).fetchone()[0]
        if existe == 0: conn.execute("INSERT INTO employes (nom, prenom, poste, telephone, salaire, base_vie, photo, dossier, matricule, statut) VALUES (?,?,?,?,?,?,?,?,?,?)", (r[1], r[2], r[4], r[3], r[6] or 0, r[5], r[10], r[11], '', '✅ Actif'))
        conn.execute("UPDATE recruts SET statut='✅ Embauché' WHERE id=?", (id,)); conn.commit()
    conn.close(); return redirect('/recruts')
@app.route('/recruts/rejeter/<int:id>')
def recruts_rejeter(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("UPDATE recruts SET statut='🔴 Rejeté' WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/recruts')
@app.route('/recruts/supprimer/<int:id>')
def recruts_supprimer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("DELETE FROM recruts WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/recruts')
@app.route('/apercu/permissions/<int:id>')
def apercu_perm_one(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); p = conn.execute("SELECT * FROM permissions WHERE id=?", (id,)).fetchone(); conn.close()
    retour = p[10] if len(p) > 10 else None; statut = calculer_statut(p[5], retour); lst = list(p)
    while len(lst) < 11: lst.append(None)
    lst = lst[:11] + [statut]; return render_template_string(PAGE_APERCU_PERM, p=lst)
@app.route('/apercu/avertissements/<int:id>')
def apercu_avert_one(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); a = conn.execute("SELECT * FROM avertissements WHERE id=?", (id,)).fetchone(); nb_total = conn.execute("SELECT COUNT(*) FROM avertissements WHERE nom_prenom=?", (a[1],)).fetchone()[0]; conn.close(); return render_template_string(PAGE_APERCU_AVERT, a=a, nb_total=nb_total)
@app.route('/export_excel')
def export_excel():
    if not is_admin(): return redirect('/login')
    base_vie_filtre = request.args.get('base_vie','').strip(); conn = sqlite3.connect('employes.db')
    if base_vie_filtre: employes = conn.execute("SELECT nom, prenom, poste, matricule, base_vie, telephone, salaire, statut FROM employes WHERE base_vie=? ORDER BY nom", (base_vie_filtre,)).fetchall()   
    else: employes = conn.execute("SELECT nom, prenom, poste, matricule, base_vie, telephone, salaire, statut FROM employes ORDER BY nom").fetchall()
    nb_avert = {r[0]: r[1] for r in conn.execute("SELECT nom_prenom, COUNT(*) FROM avertissements GROUP BY nom_prenom").fetchall()}; conn.close()
    output = io.StringIO(); writer = csv.writer(output, delimiter=';'); writer.writerow(['Nom','Prenom','Poste','Matricule','Base Vie','Telephone','Salaire GNF','Statut','Nb Avertissements'])
    for e in employes: writer.writerow(list(e) + [nb_avert.get(e[0]+' '+e[1], 0)])
    fname = f"Employes_CRCC14_{base_vie_filtre}.csv" if base_vie_filtre else "Employes_CRCC14.csv"
    return Response(output.getvalue(), mimetype='application/vnd.ms-excel', headers={'Content-Disposition':f'attachment; filename={fname}'})
@app.route('/ajouter', methods=['GET', 'POST'])
def ajouter():
    if not is_admin(): return redirect('/login')
    if request.method == 'GET': return redirect('/')
    photo = save_file(request.files.get('photo'))
    dossier = save_file(request.files.get('dossier'))
    bv = get_base_vie(request.form)
    if not bv: bv = 'Conakry'
    conn = sqlite3.connect('employes.db'); conn.execute("INSERT INTO employes (nom, prenom, poste, telephone, salaire, base_vie, photo, dossier, matricule, statut) VALUES (?,?,?,?,?,?,?,?,?,?)", (request.form['nom'], request.form['prenom'], request.form['poste'], request.form['telephone'], request.form['salaire'], bv, photo, dossier, generer_matricule(), '✅ Actif')); conn.commit(); conn.close(); return redirect('/')
@app.route('/modifier/<int:id>', methods=['GET','POST'])
def modifier(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db')
    if request.method == 'POST':
        e = conn.execute("SELECT * FROM employes WHERE id=?", (id,)).fetchone(); photo = save_file(request.files.get('photo')) or e[7]; dossier = save_file(request.files.get('dossier')) or e[8]; bv = get_base_vie(request.form)
        if not bv: bv = e[6]
        conn.execute("UPDATE employes SET nom=?, prenom=?, poste=?, telephone=?, salaire=?, base_vie=?, photo=?, dossier=?, matricule=? WHERE id=?", (request.form['nom'], request.form['prenom'], request.form['poste'], request.form['telephone'], request.form['salaire'], bv, photo, dossier, request.form.get('matricule',''), id)); conn.commit(); conn.close(); return redirect('/')
    e = conn.execute("SELECT * FROM employes WHERE id=?", (id,)).fetchone(); conn.close(); return render_template_string(PAGE_MODIFIER, e=e, bases=BASES)
@app.route('/supprimer/<int:id>')
def supprimer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("DELETE FROM employes WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/')
@app.route('/permissions')
def permissions():
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); perms_raw = conn.execute("SELECT * FROM permissions ORDER BY id DESC").fetchall(); employes = conn.execute("SELECT * FROM employes ORDER BY nom").fetchall(); conn.close()
    perms_final = []
    for p in perms_raw:
        retour = p[10] if len(p) > 10 else None; statut = calculer_statut(p[5], retour); lst = list(p)
        while len(lst) < 11: lst.append(None)
        lst = lst[:11] + [statut]; perms_final.append(lst)
    return render_template_string(PAGE_PERMISSIONS, perms=perms_final, total=len(perms_final), employes=employes, total_jours=0, nb_retard=0)
@app.route('/permissions/ajouter', methods=['POST'])
def perm_ajouter():
    if not is_admin(): return redirect('/login')
    nb = calculer_jours(request.form['date_depart'], request.form['date_arrivee']); statut = calculer_statut(request.form['date_arrivee'], None)
    conn = sqlite3.connect('employes.db'); conn.execute("INSERT INTO permissions (nom_prenom, telephone, fonction, date_depart, date_arrivee, motif, nb_jours, observations, signature, date_retour_reel, statut) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (request.form['nom_prenom'], request.form['telephone'], request.form['fonction'], request.form['date_depart'], request.form['date_arrivee'], request.form['motif'], nb, request.form['observations'], request.form.get('signature',''), None, statut)); conn.commit(); conn.close(); return redirect('/permissions')
@app.route('/permissions/retour/<int:id>', methods=['POST'])
def perm_retour(id):
    if not is_admin(): return redirect('/login')
    date_reel = request.form.get('date_retour_reel'); conn = sqlite3.connect('employes.db'); p = conn.execute("SELECT * FROM permissions WHERE id=?", (id,)).fetchone(); statut = calculer_statut(p[5], date_reel); conn.execute("UPDATE permissions SET date_retour_reel=?, statut=? WHERE id=?", (date_reel, statut, id)); conn.commit(); conn.close(); return redirect('/permissions')
@app.route('/permissions/supprimer/<int:id>')
def perm_supprimer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("DELETE FROM permissions WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/permissions')
@app.route('/avertissements')
def avertissements():
    if not is_admin(): return redirect('/login')
    q = request.args.get('q','').strip(); conn = sqlite3.connect('employes.db')
    if q: av = conn.execute("SELECT * FROM avertissements WHERE nom_prenom LIKE ? ORDER BY id DESC", ('%'+q+'%',)).fetchall()
    else: av = conn.execute("SELECT * FROM avertissements ORDER BY id DESC").fetchall()
    employes = conn.execute("SELECT * FROM employes ORDER BY nom").fetchall(); nb_par_nom = {r[0]: r[1] for r in conn.execute("SELECT nom_prenom, COUNT(*) FROM avertissements GROUP BY nom_prenom").fetchall()}; conn.close()
    return render_template_string(PAGE_AVERT, avertissements=av, total=len(av), employes=employes, nb_par_nom=nb_par_nom, q=q)
@app.route('/avertissements/ajouter', methods=['POST'])
def avert_ajouter():
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("INSERT INTO avertissements (nom_prenom, telephone, fonction, date_avert, motif, gravite, observations, signature) VALUES (?,?,?,?,?,?,?,?)", (request.form['nom_prenom'], request.form['telephone'], request.form['fonction'], request.form['date_avert'], request.form['motif'], request.form['gravite'], request.form['observations'], request.form.get('signature',''))); conn.commit(); conn.close(); return redirect('/avertissements')
@app.route('/avertissements/supprimer/<int:id>')
def avert_supprimer(id):
    if not is_admin(): return redirect('/login')
    conn = sqlite3.connect('employes.db'); conn.execute("DELETE FROM avertissements WHERE id=?", (id,)); conn.commit(); conn.close(); return redirect('/avertissements')
@app.route('/liste-administration')
def liste_administration():
    if not is_admin():
        return redirect('/')
    conn = sqlite3.connect('employes.db')
    conn.row_factory = sqlite3.Row
    rows = conn.execute('SELECT nom, prenom, fonction, telephone, photo, dossier, statut FROM employes').fetchall()
    conn.close()
    html = '<h2>Liste Administration</h2><table border=1><tr><th>Nom</th><th>Prenom</th><th>Fonction</th><th>Telephone</th><th>Photo</th><th>Dossiers</th><th>Statut</th></tr>'
    for r in rows:html += '</table>'
    return html
if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)

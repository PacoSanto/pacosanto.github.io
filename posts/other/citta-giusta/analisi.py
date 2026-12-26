"""Qualità della Vita 2026 riletta a 25-35 anni.
Dati: Il Sole 24 ORE, Qualità della Vita 2026 (14 dicembre 2026), CC-BY-NC-4.0. Elaborazione propria.
Codice: (c) 2026 Francesco Santoro De Vico, licenza MIT (LICENSE.txt). La licenza MIT non riguarda i dati.
Uso: python analisi.py   (legge il CSV accanto allo script, scrive in ./output e ./figure)
"""
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import statsmodels.api as sm
from scipy.cluster.hierarchy import dendrogram, linkage, fcluster
from scipy.stats import spearmanr
from scipy.stats.mstats import winsorize
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import ExtraTreesRegressor, GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, RidgeCV
from sklearn.metrics import adjusted_rand_score as ari, r2_score, silhouette_score
from sklearn.model_selection import KFold, LeaveOneGroupOut, StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.stats.outliers_influence import variance_inflation_factor

QUI = Path(__file__).resolve().parent
OUT, FIG = QUI / "output", QUI / "figure"
OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
SEED, NSIM, NBOOT = 42, 2000, 200
MIE = ["Milano", "Trento", "Roma", "Venezia", "Padova", "Brescia", "Torino",
       "Cosenza", "Palermo", "Napoli", "Trapani", "Taranto"]
RETR, CASA = "Retribuzione media dei lavoratori dipendenti", "Mensilità di stipendio per comprare casa"
GIOV, ISEE = "Qualità della vita dei giovani", "Famiglie con Isee basso"
INFL, BANDA, BANK = "Inflazione indice generale", "Banda larga 100 mbps", "Home e corporate banking per servizio alle famiglie"
ONLINE = "Comuni con servizi per le famiglie interamente online"
STORIA = ["Brescia", "Padova", "Torino", "Trento", "Milano", "Cosenza", "Taranto"]   # Cosenza = Rossano, Taranto = Martina Franca

# ============================================================ 1. DATI E QUALITÀ
df = pd.read_csv(QUI / "20261214QDV2026001.csv")
df.columns = ["istat", "nuts", "cod", "prov", "val", "ind", "um", "anno", "fonte"]
df["nuts"] = df["nuts"].str.strip()                     # 360 codici hanno spazi in coda
ORD = list(dict.fromkeys(df["ind"]))                    # ordine originale: 6 settori x 15
wide = df.pivot(index="prov", columns="ind", values="val")[ORD]   # pivot fallisce se ci sono duplicati
assert wide.shape == (107, 90)
def macro(c): return "Nord" if c[:3] in ("ITC", "ITH") else "Centro" if c[:3] == "ITI" else "Sud e Isole"
area = df.drop_duplicates("prov").set_index("prov")["nuts"].map(macro).reindex(wide.index)
info = df.drop_duplicates("ind").set_index("ind")[["um", "anno", "fonte"]].reindex(ORD)

n_mancanti = int(wide.isna().sum().sum())
zeri = {c: list(wide.index[wide[c] == 0]) for c in ORD if (wide[c] == 0).any()}
righe = []
for c in ORD:
    q1, q3 = wide[c].quantile([.25, .75]); k = 3 * (q3 - q1)
    for p, v in wide[c][(wide[c] < q1 - k) | (wide[c] > q3 + k)].items():
        righe.append((c, p, v, wide[c].median()))
outlier = pd.DataFrame(righe, columns=["indicatore", "provincia", "valore", "mediana"])
outlier.to_csv(OUT / "outlier.csv", index=False)
ident_ca_ss = [c for c in ORD if wide.at["Cagliari", c] == wide.at["Sud Sardegna", c]]

# ============================================================ 2. MAPPA INDICATORI
SETTORI = ["Ricchezza e consumi", "Affari e lavoro", "Demografia, salute e società",
           "Ambiente e servizi", "Giustizia e sicurezza", "Cultura e tempo libero"]
NEG = set("""Mensilità di stipendio per comprare casa|Inflazione prodotti alimentari e bevande non alcoliche|Inflazione indice generale|Famiglie con Isee basso|Disuguaglianza del reddito netto|Tasso di ingresso in sofferenza dei prestiti bancari alle famiglie|Tempi medi di vendita del residenziale|Esposizione debitoria ponderata|Tasso di mancata partecipazione al lavoro|Lavoro: infortuni mortali o con inabilità permanente|Cessazioni|Imprese in procedura concorsuale|Numero di ore cig autorizzate|Numero pensioni di vecchiaia|Tasso di disoccupazione giovanile|Emigrazione ospedaliera|Iscritti all'Aire|Indice della solitudine|Mortalità per tumore|Indice di dipendenza anziani|Consumo di farmaci per depressione|Qualità dell'aria - Pm10|Rischio alluvione|Rischio frana|Consumi finali di energia|Mortalità di 15-34enni per incidenti stradali|Indice di criminalità - totale dei delitti denunciati|Reati legati agli stupefacenti (spaccio, produzione, ecc.)|Delitti informatici|Furti con strappo|Rapine in pubblica via|Indice di litigiosità|Durata media dei procedimenti civili|Danneggiamenti|Percezione di insicurezza|Quota cause pendenti ultratriennali|Mortalità stradale in ambito extraurbano|Infortuni sul lavoro con menomazioni""".split("|"))
assert NEG <= set(ORD)
# Direzione per un 25-35enne: come il Sole, salvo questi casi che considero neutri/ambigui
DUBBI = {
 "Numero pensioni di vecchiaia": "misura l'età della popolazione, non un pregio o difetto per un giovane",
 "Reddito medio delle pensioni di vecchiaia": "riguarda i pensionati",
 "Imprese straniere": "composizione demografica del tessuto d'impresa, non qualità",
 "Immigrati regolari residenti": "il Sole lo legge come attrattività; non è di per sé meglio o peggio",
 "Iscritti all'Aire": "riflette l'emigrazione storica oltre a quella recente",
 "Indice della solitudine": "a 25-35 anni vivere soli può essere autonomia, non isolamento",
 "Quoziente di natalità": "poco pertinente per chi non ha figli",
 "Tempi medi di vendita del residenziale": "conta per chi vende; mercato lento può voler dire prezzi trattabili",
 "Cessazioni": "può indicare crisi o ricambio",
 "Spesa delle famiglie per il consumo di beni durevoli": "insieme reddito e costo",
 "Consumi finali di energia": "dipende da clima e industria",
 "Indice di litigiosità": "dipende anche dall'accesso alla giustizia",
 "Ingressi agli spettacoli": "biglietti PER spettacolo: pochi grandi eventi alzano il valore (Crotone è prima)",
 "Luoghi dello spettacolo": "densità per abitante: favorisce province piccole e turistiche",
 "Banda larga 100 mbps": "l'unità parla di copertura FTTC: Taranto è prima e Milano 87ª, forse perché dove c'è fibra fino a casa la FTTC conta meno (da verificare)",
 "Farmacie": "densità più alta dove i comuni sono piccoli e dispersi",
}
CAPOLUOGO = {"Illuminazione pubblica sostenibile": "dichiarato nell'unità di misura",
             "Consumi finali di energia": "dichiarato nell'unità di misura",
             CASA: "zona semicentrale: quasi certamente il capoluogo",
             "Qualità dell'aria - Pm10": "fonte Ecosistema urbano: capoluoghi",
             "Ecosistema urbano": "classifica dei capoluoghi",
             "Inflazione indice generale": "Istat la rileva su comuni campione",
             "Inflazione prodotti alimentari e bevande non alcoliche": "Istat la rileva su comuni campione"}
COMPOSITI = ["Qualità della vita delle donne", GIOV, "Qualità della vita degli anziani",
             "Qualità della vita dei bambini", "Ecosistema urbano", "Indice del clima",
             "Indice di Sportività", "Qualità delle amministrazioni locali"]

SCHEMA = {
 "Lavoro e carriera": ["Tasso di occupazione", "Tasso di disoccupazione giovanile",
    "Tasso di mancata partecipazione al lavoro", RETR, "Startup innovative",
    "Laureati e altri titoli terziari (25-39 anni)"],
 "Costo della vita": [CASA, INFL],                                       # tolto Isee: è povertà, non prezzi
 "Formazione e cultura": ["Partecipazione alla formazione continua", "Offerta culturale", "Librerie"],
 "Vita sociale": ["Indice di Sportività", "Enti del Terzo settore"],      # tolto l'indice giovani (composito)
 "Servizi digitali": [ONLINE, BANK],                                      # banda larga FTTC sostituita
 "Sicurezza": ["Indice di criminalità - totale dei delitti denunciati", "Percezione di insicurezza"],
 "Salute e ambiente": ["Speranza di vita alla nascita", "Qualità dell'aria - Pm10"],
 "Dinamicità demografica": ["Saldo migratorio", "Indice di dipendenza anziani"]}
DIM = list(SCHEMA)
PESI = {"Base 25-35":              [30, 20, 15, 10, 10,  5,  5,  5],
        "Fare ricerca":            [20, 25, 25, 10, 10,  3,  3,  4],
        "Primo lavoro in azienda": [40, 25,  5, 10,  8,  5,  4,  3],
        "Mettere da parte":        [30, 50,  2,  3,  5,  5,  3,  2],
        "Vivere la città":         [15,  5, 35, 25, 10,  5,  0,  5],
        "Rallentare":              [10, 20,  5, 15,  5, 20, 25,  0],
        "Pesi uguali":             [12.5] * 8}
PESI = pd.DataFrame(PESI, index=DIM) / 100
assert np.allclose(PESI.sum(), 1)
sgn = pd.Series({c: -1 if c in NEG else 1 for c in ORD})
dim_di = {i: d for d, l in SCHEMA.items() for i in l}
testo = {1: "più alto = meglio", -1: "più alto = peggio"}
mappa = pd.DataFrame({
    "settore_sole": [SETTORI[i // 15] for i in range(90)],
    "dimensione_indice_25_35": [dim_di.get(c, "") for c in ORD],
    "direzione_sole": [testo[sgn[c]] for c in ORD],
    "direzione_25_35": ["neutro/ambiguo" if c in DUBBI else testo[sgn[c]] for c in ORD],
    "composito": ["sì" if c in COMPOSITI else "" for c in ORD],
    "solo_capoluogo_o_campione": [CAPOLUOGO.get(c, "") for c in ORD],
    "nota": [DUBBI.get(c, "") for c in ORD]}, index=pd.Index(ORD, name="indicatore")).join(info)
mappa.to_csv(OUT / "indicatori_mappa.csv")

# ============================================================ 3. PREPROCESSING
X0 = wide.copy()
for c in ORD: X0[c] = X0[c].fillna(X0.groupby(area)[c].transform("median"))   # salvaguardia: 0 mancanti
W = X0.apply(lambda s: pd.Series(np.asarray(winsorize(s.values, limits=(.05, .05))), index=s.index))
zs = lambda t: (t - t.mean()) / t.std(ddof=0)
Z, Zraw = zs(W), zs(X0)
rank = lambda s: s.rank(ascending=False, method="min").astype(int)

# ---- classifica del Sole ricostruita: 0-1000 per indicatore, media semplice
mm = (wide - wide.min()) / (wide.max() - wide.min()) * 1000
mm.loc[:, sgn < 0] = 1000 - mm.loc[:, sgn < 0]
sole = pd.DataFrame({"punti": mm.mean(axis=1)}); sole["pos"] = rank(sole["punti"])
# controllo con valori pubblicati dal Sole (PDF del 14/12/2026): se le direzioni fossero sbagliate, si ferma qui
for p, (po, pu) in {"Lecco": (1, 610.1), "Bolzano": (2, 608.6), "Milano": (5, 604.4), "Roma": (43, 548.5), "Brindisi": (87, 460.1),
                    "Napoli": (104, 413.3), "Reggio Calabria": (107, 393.7)}.items():
    assert sole.at[p, "pos"] == po and abs(sole.at[p, "punti"] - pu) < .06, (p, sole.loc[p].to_dict())
sole["pos_giovani"] = rank(wide[GIOV])                    # indice "Qualità della vita dei giovani" del Sole

# ============================================================ 4. PCA, CLUSTER, SIMILI
def fai_pca(z):
    p = PCA().fit(z); v = p.explained_variance_ratio_
    return p, v, int(np.searchsorted(v.cumsum(), .70) + 1)
pca, var, npc = fai_pca(Z)
assi = [f"PC{i+1}" for i in range(90)]
S = pd.DataFrame(pca.transform(Z), index=Z.index, columns=assi)
L = pd.DataFrame(pca.components_.T, index=ORD, columns=assi)
for pc, rif in (("PC1", RETR), ("PC2", "Indice di criminalità - totale dei delitti denunciati")):
    if L.at[rif, pc] < 0: S[pc] *= -1; L[pc] *= -1
L.iloc[:, :3].round(3).to_csv(OUT / "pca_loadings.csv"); S.iloc[:, :npc].round(3).to_csv(OUT / "pca_punteggi.csv")
corr12 = pd.DataFrame({pc: Z.corrwith(S[pc]) for pc in assi[:3]})
_, var_nc, npc_nc = fai_pca(Z.drop(columns=COMPOSITI))
S_nc = PCA(2).fit_transform(Z.drop(columns=COMPOSITI))

def km(X, k, s=0, n=20): return KMeans(k, n_init=n, random_state=s).fit(X)
def valuta(X):
    rng, r = np.random.default_rng(SEED), []
    for k in range(2, 9):
        base = km(X, k); lab = base.labels_
        boot = [ari(lab, km(X[rng.integers(0, len(X), len(X))], k, b, 5).predict(X)) for b in range(NBOOT)]
        seeds = [ari(lab, KMeans(k, n_init=1, random_state=s).fit_predict(X)) for s in range(50)]
        ward = fcluster(linkage(X, "ward"), k, "maxclust")
        r.append((k, silhouette_score(X, lab), silhouette_score(X, ward), np.mean(boot), np.mean(seeds), ari(lab, ward)))
    return pd.DataFrame(r, columns=["k", "silhouette_kmeans", "silhouette_ward", "ari_bootstrap", "ari_seed", "ari_kmeans_ward"]).set_index("k")
XC = S.iloc[:, :npc].values
val = valuta(XC); val3 = valuta(S.iloc[:, :3].values)
val.round(3).to_csv(OUT / "cluster_validazione.csv"); val3.round(3).to_csv(OUT / "cluster_validazione_3pc.csv")
clus = {}
for k in (2, 3, 4):
    lab = pd.Series(km(XC, k).labels_, index=S.index)
    clus[k] = lab.map({l: i + 1 for i, l in enumerate(S["PC1"].groupby(lab).mean().sort_values(ascending=False).index)})
D = pd.DataFrame(np.linalg.norm(XC[:, None] - XC[None], axis=2), index=S.index, columns=S.index)
D3 = pd.DataFrame(np.linalg.norm(S.iloc[:, :3].values[:, None] - S.iloc[:, :3].values[None], axis=2), index=S.index, columns=S.index)
simili = {c: D[c].drop(c).nsmallest(3) for c in MIE}
simili3 = {c: D3[c].drop(c).nsmallest(3).index.tolist() for c in MIE}
pd.DataFrame([(c, i + 1, p, round(d, 2), p in simili3[c]) for c, s in simili.items() for i, (p, d) in enumerate(s.items())],
             columns=["città", "ordine", "simile", "distanza", "anche_con_3_PC"]).to_csv(OUT / "province_simili.csv", index=False)

# ============================================================ 5. INDICE 25-35
def dimensioni(schema, z=Z, ristd=True):
    d = pd.DataFrame({n: (z[l] * sgn[l]).mean(axis=1) for n, l in schema.items()})
    return zs(d) if ristd else d
dim = dimensioni(SCHEMA)
idx = dim @ PESI; pos = idx.apply(rank)
base = PESI["Base 25-35"]
def var_schema(**kw): return {**SCHEMA, **{k.replace("_", " "): v for k, v in kw.items()}}
CARR = [BANDA, BANK]
orig = {("Servizi digitali" if k == "Servizi digitali" else k): v for k, v in
        var_schema(Vita_sociale=[GIOV] + SCHEMA["Vita sociale"], Costo_della_vita=[CASA, INFL, ISEE], Servizi_digitali=CARR).items()}
VAR = {"script originale": dimensioni(orig, ristd=False) @ base,
       "BASE": idx["Base 25-35"],
       "base + Isee basso nel costo": dimensioni(var_schema(Costo_della_vita=[CASA, INFL, ISEE])) @ base,
       "base, costo = solo casa": dimensioni(var_schema(Costo_della_vita=[CASA])) @ base,
       "base, banda larga al posto dei Comuni online": dimensioni(var_schema(Servizi_digitali=CARR)) @ base,
       "base, senza winsorizing": dimensioni(SCHEMA, Zraw) @ base}
vpos = pd.DataFrame(VAR).apply(rank); vpos.to_csv(OUT / "indice_varianti.csv")

rng = np.random.default_rng(SEED)
def simula(alpha):
    P = rng.dirichlet(alpha, NSIM); return pd.DataFrame(dim.values @ P.T, index=dim.index).rank(ascending=False)
simU, simC = simula(np.ones(8)), simula(base.values * 50)     # pesi qualsiasi / pesi vicini ai miei
q = lambda s, n: s.quantile([.05, .5, .95], axis=1).T.set_axis([f"{n}_p5", f"{n}_mediana", f"{n}_p95"], axis=1)
ris = dim.round(6).assign(Area=area, Cluster2=clus[2], Cluster3=clus[3], Cluster4=clus[4], Indice=idx["Base 25-35"].round(3),
      **{f"Pos_{c}": pos[c] for c in pos}, Pos_Sole=sole["pos"], Pos_Sole_giovani=sole["pos_giovani"], Punti_Sole=sole["punti"].round(1))
ris = ris.join(q(simU, "pesi_liberi").round(0)).join(q(simC, "pesi_vicini").round(0))
ris["Scarto_vs_Sole"] = ris["Pos_Sole"] - ris["Pos_Base 25-35"]            # positivo = guadagna con il mio indice
# ---- multiverso: tutte le combinazioni di 5 scelte di metodo x 50 pesi vicini ai miei
def winz(p): return X0.apply(lambda s: pd.Series(np.asarray(winsorize(s.values, limits=(p, p))), index=s.index)) if p else X0
NORM = {"z": zs, "minmax": lambda t: (t - t.min()) / (t.max() - t.min()), "ranghi": lambda t: t.rank(pct=True)}
SOC2 = SCHEMA["Vita sociale"] + ["Palestre, piscine, centri per il benessere e terme", "Ristoranti (incluse le attività di ristorazione mobile)"]
mult, chi = [], []
for pw in (0, .05, .10):
    for nn, f in NORM.items():
        zz = f(winz(pw))
        for ic, co in enumerate(([CASA, INFL], [CASA], [CASA, INFL, ISEE])):
            for iv, se in enumerate(([ONLINE, BANK], CARR, [ONLINE])):
                for so in (SCHEMA["Vita sociale"], SOC2):
                    dd = dimensioni(var_schema(Costo_della_vita=co, Servizi_digitali=se, Vita_sociale=so), zz)
                    mult.append(pd.DataFrame(dd.values @ rng.dirichlet(base.values * 50, 50).T, index=dim.index).rank(ascending=False))
                    chi.append((pw, nn, ic, iv, len(so)))
MULT = pd.concat(mult, axis=1)
ris = ris.join(q(MULT, "multiverso").round(0)); ris["multiverso_quota_top20"] = (MULT <= 20).mean(axis=1).round(5)
ris["prezzo_60mq_implicito"] = (wide[CASA] * wide[RETR] / 13).round(-3)

# ---- preferenze inverse: con quali priorità ciascuna delle mie 7 città batte le altre 6?
Pinv = rng.dirichlet(np.ones(8), 100_000)
vince = (dim.loc[STORIA].values @ Pinv.T).argmax(axis=0)
inv = pd.DataFrame([Pinv[vince == i].mean(axis=0) if (vince == i).any() else np.full(8, np.nan) for i in range(7)], index=STORIA, columns=DIM)
inv.insert(0, "quota_vittorie", [(vince == i).mean() for i in range(7)]); inv.round(4).to_csv(OUT / "preferenze_inverse.csv")
vince_it = pd.Series((dim.values @ Pinv.T).argmax(axis=0)).value_counts(normalize=True)
vince_it.index = dim.index[vince_it.index]; vince_it.round(4).to_csv(OUT / "vincitrici_italia.csv", header=["quota_vittorie"])
ris.sort_values("Pos_Base 25-35").to_csv(OUT / "indice_province.csv")
ris.loc[MIE].sort_values("Pos_Base 25-35").to_csv(OUT / "indice_mie_citta.csv")

# ============================================================ 6. REGRESSIONE (descrittiva)
PRED = ["Laureati e altri titoli terziari (25-39 anni)", "Startup innovative", BANDA,
        "Quota di export sul Pil", "Tasso di occupazione"]
def ols(cols, z=Z, extra=None):
    A = z[cols] if extra is None else pd.concat([z[cols], extra], axis=1)
    A = sm.add_constant(A.astype(float)); m = sm.OLS(z[RETR], A).fit(cov_type="HC3")
    vif = pd.Series([variance_inflation_factor(A.values, i) for i in range(1, A.shape[1])], index=A.columns[1:])
    return m, vif
m_orig, _ = ols(PRED + [CASA]); m, vif = ols(PRED); mraw, _ = ols(PRED, Zraw)
m_area, _ = ols(PRED, extra=pd.get_dummies(area)[["Centro", "Sud e Isole"]])
ridge = RidgeCV(alphas=np.logspace(-2, 3, 60)).fit(Z[PRED], Z[RETR])
reg = pd.DataFrame({"beta": m.params, "ic_inf": m.conf_int()[0], "ic_sup": m.conf_int()[1], "p_HC3": m.pvalues, "VIF": vif,
      "beta_ridge": pd.Series(ridge.coef_, PRED), "beta_con_area": m_area.params, "p_con_area": m_area.pvalues,
      "beta_senza_winsor": mraw.params}).reindex(["const"] + PRED + ["Centro", "Sud e Isole"])
reg.round(3).to_csv(OUT / "regressione_retribuzione.csv")

# ============================================================ 6b. MACHINE LEARNING (sempre fuori campione)
SEMPLICI = [c for c in ORD if c not in COMPOSITI]
# (i) quanto si riconosce la geografia dai soli indicatori?
gX, gy = X0[SEMPLICI].values, area.values
clf = {"logistica": make_pipeline(StandardScaler(), LogisticRegression(C=.02, max_iter=3000)),
       "random forest": RandomForestClassifier(200, min_samples_leaf=2, random_state=SEED, n_jobs=4)}
geo, prob = {}, {}
for n_, m_ in clf.items():
    ps = [cross_val_predict(m_, gX, gy, cv=StratifiedKFold(10, shuffle=True, random_state=s), method="predict_proba") for s in range(5)]
    prob[n_] = pd.DataFrame(np.mean(ps, axis=0), index=wide.index, columns=sorted(set(gy)))
    geo[n_] = float(np.mean([(np.array(sorted(set(gy)))[p.argmax(1)] == gy).mean() for p in ps]))
pg = (prob["logistica"] + prob["random forest"]) / 2
fuori = pg.assign(area=area, sembra=pg.idxmax(axis=1)); fuori[fuori.area != fuori.sembra].round(2).to_csv(OUT / "ml_geografia_fuori_posto.csv")
# (ii) si prevede lo stipendio medio dagli altri indicatori? esclusi quelli che lo contengono o quasi
VIETATI = {RETR, CASA, "Esposizione debitoria ponderata", "Valore aggiunto per abitante", "Reddito medio delle pensioni di vecchiaia"}
FEAT = [c for c in SEMPLICI if c not in VIETATI]
sX, sy = X0[FEAT].values, np.log(X0[RETR].values)
regione = df.drop_duplicates("prov").set_index("prov")["nuts"].str[:4].reindex(wide.index).values
reg_ml = {"ridge": make_pipeline(StandardScaler(), RidgeCV(np.logspace(0, 4, 25))),
          "random forest": RandomForestRegressor(200, min_samples_leaf=2, max_features=.33, random_state=SEED, n_jobs=4),
          "extra trees": ExtraTreesRegressor(200, min_samples_leaf=2, max_features=.5, random_state=SEED, n_jobs=4),
          "gradient boosting": GradientBoostingRegressor(n_estimators=200, max_depth=2, learning_rate=.05, subsample=.7, max_features=.3, random_state=SEED)}
righe, oof = [], {}
for n_, m_ in reg_ml.items():
    pr = [cross_val_predict(m_, sX, sy, cv=KFold(10, shuffle=True, random_state=s)) for s in range(3)]
    prg = cross_val_predict(m_, sX, sy, cv=LeaveOneGroupOut(), groups=regione)
    oof[n_] = np.mean(pr, axis=0)
    righe.append((n_, np.mean([r2_score(sy, p) for p in pr]), r2_score(sy, prg), np.exp(np.abs(sy - oof[n_])).mean() - 1))
ml = pd.DataFrame(righe, columns=["modello", "R2_province_nuove", "R2_regioni_nuove", "errore_medio_relativo"]).set_index("modello")
ml.round(3).to_csv(OUT / "ml_retribuzione.csv")
migliore = ml["R2_regioni_nuove"].idxmax()
atteso = pd.DataFrame({"osservata": X0[RETR], "attesa": np.exp(oof[migliore])}, index=wide.index)
atteso["scarto_pct"] = (atteso.osservata / atteso.attesa - 1) * 100; atteso.round(1).sort_values("scarto_pct").to_csv(OUT / "ml_retribuzione_attesa.csv")
# importanza per permutazione dei 6 settori, fuori campione (indicatori correlati permutati insieme)
sett = {n_: [FEAT.index(c) for c in FEAT if SETTORI[ORD.index(c) // 15] == n_] for n_ in SETTORI}
imp = {n_: [] for n_ in SETTORI}; rp = np.random.default_rng(SEED)
for tr, te in KFold(10, shuffle=True, random_state=0).split(sX):
    mm_ = reg_ml[migliore].fit(sX[tr], sy[tr]); e0 = np.mean((mm_.predict(sX[te]) - sy[te]) ** 2)
    for n_, c_ in sett.items():
        for _ in range(5):
            xp = sX[te].copy(); xp[:, c_] = sX[rp.permutation(len(sX))[:len(te)]][:, c_]
            imp[n_].append((np.mean((mm_.predict(xp) - sy[te]) ** 2) - e0) / sy.var())
imp = pd.Series({k: np.mean(v) for k, v in imp.items()}).sort_values(ascending=False); imp.round(3).to_csv(OUT / "ml_importanza_settori.csv", header=["perdita_R2"])

# ============================================================ 7. CORRELAZIONI
CHIAVE = {"Tasso di occupazione": "Occupazione", "Tasso di disoccupazione giovanile": "Disoccup. giovanile", RETR: "Retribuzione media",
          CASA: "Mensilità per la casa", ISEE: "Isee basso", PRED[0]: "Laureati 25-39", "Startup innovative": "Startup innovative",
          "Partecipazione alla formazione continua": "Formazione continua", "Offerta culturale": "Offerta culturale",
          "Banda larga 100 mbps": "Banda larga", "Indice di criminalità - totale dei delitti denunciati": "Criminalità",
          "Saldo migratorio": "Saldo migratorio"}
corr = wide[list(CHIAVE)].rename(columns=CHIAVE).corr(method="spearman"); corr.round(3).to_csv(OUT / "correlazioni_spearman.csv")

# ============================================================ 8. FIGURE
INK, INK2, GRID = "#191919", "#666666", "#e4e4e4"
COL = {"Nord": "#257de0", "Centro": "#f47230", "Sud e Isole": "#00b894"}
plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK,
    "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
    "axes.titleweight": "bold", "axes.axisbelow": True, "grid.color": GRID, "savefig.dpi": 150, "savefig.bbox": "tight"})
def salva(n): plt.savefig(FIG / n); plt.close()
def legenda(ax, **k): ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=c, label=a) for a, c in COL.items()], frameon=False, **k)

fig, ax = plt.subplots(figsize=(7, 3.6)); n = 15
ax.bar(range(1, n + 1), var[:n] * 100, color=COL["Nord"], width=.7); ax.grid(axis="y")
for i in range(3): ax.text(i + 1, var[i] * 100 + .5, f"{var[i]*100:.1f}%".replace(".", ","), ha="center")
ax.set(title=f"Scree plot: servono {npc} componenti per il 70% della varianza", xlabel="Componente", ylabel="% di varianza", xticks=range(1, n + 1)); salva("scree.png")

fig, ax = plt.subplots(figsize=(9, 6.6)); ax.axhline(0, color=GRID); ax.axvline(0, color=GRID)
ax.scatter(S.PC1, S.PC2, c=area.map(COL), s=26, alpha=.35, lw=0)
ax.scatter(S.PC1[MIE], S.PC2[MIE], c=area[MIE].map(COL), s=85, edgecolor="white", lw=1.5, zorder=3)
for c in MIE: ax.annotate(c, (S.PC1[c], S.PC2[c]), xytext=(7, -13 if c in ("Padova", "Trapani") else 4), textcoords="offset points", weight="bold", fontsize=9)
ax.set(title="Le 107 province nello spazio delle prime due componenti", xlabel=f"PC1 ({var[0]:.0%}): benessere economico e lavoro →", ylabel=f"PC2 ({var[1]:.0%}): densità urbana, reati e connettività →")
legenda(ax, loc="lower left"); salva("biplot.png")

fig, ax = plt.subplots(figsize=(11, 4.6)); lk = linkage(XC, "ward")
dn = dendrogram(lk, labels=list(S.index), ax=ax, color_threshold=0, above_threshold_color="#999999", leaf_font_size=5.5)
for t in ax.get_xticklabels():
    t.set_color(INK if t.get_text() in MIE else "#8a8a8a"); t.set_weight("bold" if t.get_text() in MIE else "normal")
ax.set(title="Dendrogramma (Ward); in grassetto le 12 città", ylabel="Distanza"); salva("dendrogramma.png")

from matplotlib.colors import LinearSegmentedColormap
div = LinearSegmentedColormap.from_list("d", ["#dc3c3d", "#efefef", "#257de0"])
fig, ax = plt.subplots(figsize=(8.6, 7.2)); im = ax.imshow(corr, cmap=div, vmin=-1, vmax=1)
for i in range(len(corr)):
    for j in range(len(corr)):
        v = corr.iat[i, j]; ax.text(j, i, f"{v:.2f}".replace(".", ","), ha="center", va="center", fontsize=7.5, color="white" if abs(v) > .75 else INK)
ax.set_xticks(range(len(corr)), corr.columns, rotation=45, ha="right"); ax.set_yticks(range(len(corr)), corr.columns); ax.spines[:].set_visible(False)
ax.set_title("Correlazioni di Spearman tra indicatori chiave"); fig.colorbar(im, shrink=.7); salva("correlazioni.png")

r = ris.loc[MIE].sort_values("Pos_Base 25-35", ascending=False); y = np.arange(12)
fig, ax = plt.subplots(figsize=(9, 5.4)); ax.grid(axis="x")
ax.hlines(y, r.pesi_liberi_p5, r.pesi_liberi_p95, color="#d0d0d0", lw=7, label="pesi qualsiasi (5-95%)")
ax.hlines(y, r.pesi_vicini_p5, r.pesi_vicini_p95, color="#8a8a8a", lw=7, label="pesi vicini ai miei (5-95%)")
ax.scatter(r["Pos_Base 25-35"], y, c=r.Area.map(COL), s=95, edgecolor="white", lw=1.5, zorder=3, label="_")
ax.scatter(r["Pos_Sole"], y, marker="|", c=INK, s=170, lw=2, zorder=4, label="classifica del Sole")
ax.set_yticks(y, [f"{c}  {p}ª" for c, p in zip(r.index, r["Pos_Base 25-35"])]); ax.set_xlim(108, 0)
ax.set(title="Indice 25-35: posizione e quanto dipende dai pesi", xlabel="Posizione su 107 (a destra = meglio)")
h, l = ax.get_legend_handles_labels(); h += [plt.Line2D([], [], marker="o", ls="", color=c) for c in COL.values()]; l += list(COL)
ax.legend(h, l, frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(.5, -.13)); salva("indice_sensibilita.png")

import json
(OUT / "sintesi.json").write_text(json.dumps({"pesi": PESI.to_dict(), "varianza": [float(x) for x in var[:15]], "npc": npc, "geo": geo, "geo_base": float(area.value_counts(normalize=True).max()),
    "fuori": fuori[fuori.area != fuori.sembra][["area", "sembra"]].to_dict("index"), "n_multiverso": int(MULT.shape[1]), "n_inverse": 100_000, "migliore": migliore, "R2_ols": float(m.rsquared),
    "rho_sole": float(spearmanr(pos["Base 25-35"], sole.pos)[0]), "rho_giovani": float(spearmanr(pos["Base 25-35"], sole.pos_giovani)[0]),
    "cluster2": {c: int(clus[2][c]) for c in clus[2].index}}, ensure_ascii=False, indent=1))

# ============================================================ 9. RIEPILOGO
if __name__ == "__main__":
    pd.set_option("display.width", 230, "display.max_columns", 40, "display.max_rows", 200)
    P = lambda t: print("\n### " + t)
    P("QUALITÀ"); print("mancanti", n_mancanti, "| zeri", zeri); print("Cagliari = Sud Sardegna:", ident_ca_ss)
    P("SOLE ricostruito"); print(sole.sort_values("pos").round(2).iloc[[0, 1, 2, 3, 4, 86, 105, 106]].T.to_string())
    P("PCA"); print("var", var[:6].round(3), "npc70", npc, "| senza compositi", var_nc[:3].round(3), npc_nc, "corr PC1/PC2", *(round(abs(np.corrcoef(S.iloc[:, i], S_nc[:, i])[0, 1]), 3) for i in (0, 1)))
    for pc in assi[:3]: s = corr12[pc].sort_values(); print(pc, "−", s.head(7).round(2).to_dict(), "\n    +", s.tail(7).round(2).to_dict())
    P("CLUSTER (npc)"); print(val.round(3)); P("CLUSTER (3 PC)"); print(val3.round(3))
    for k in (2, 3, 4): print(k, pd.crosstab(clus[k], area).to_string(), "\n", clus[k][MIE].to_dict())
    P("ECCEZIONI k=2"); print({a: list(clus[2].index[(area == a) & (clus[2] == g)]) for a, g in (("Nord", 2), ("Centro", 2), ("Sud e Isole", 1))})
    print("k=4 gruppi", {g: list(clus[4].index[clus[4] == g]) for g in (1, 3)})
    P("ASCOLI/LECCO"); print(dim.loc[["Ascoli Piceno", "Lecco", "Bologna"]].round(2).T.to_string(), "\n", ris.loc[["Ascoli Piceno", "Lecco", "Bologna"]].filter(regex="Pos|pesi_").to_string())
    print("Spearman base con indice giovani del Sole", round(spearmanr(pos["Base 25-35"], sole.pos_giovani)[0], 3))
    P("SIMILI"); [print(c, {p: round(d, 1) for p, d in s.items()}, "| 3PC", simili3[c]) for c, s in simili.items()]
    P("INDICE"); print(ris.loc[MIE].sort_values("Pos_Base 25-35").filter(regex="Pos_|pesi_|Scarto").to_string()); print(dim.loc[MIE].round(2).to_string())
    print("top10", list(pos["Base 25-35"].sort_values().index[:10])); print("ultime5", list(pos["Base 25-35"].sort_values().index[-5:]))
    for c in pos: print("1ª", c, pos[c].idxmin(), "| Spearman con base", round(spearmanr(pos[c], pos["Base 25-35"])[0], 3), "con Sole", round(spearmanr(pos[c], sole.pos)[0], 3))
    s = ris["Scarto_vs_Sole"].sort_values(); print("perdono", s.head(8).to_dict(), "\nguadagnano", s.tail(8).to_dict())
    P("TAPPE: prime 5"); [print(c, list(pos[c].sort_values().index[:5]), pos.loc[MIE, c].to_dict()) for c in pos]
    P("INVERSE"); print(inv.round(3).to_string()); print(vince_it.head(8).round(3).to_dict())
    P("MULTIVERSO"); print(MULT.shape, "\n", ris.loc[MIE].filter(regex="multiverso|prezzo").to_string()); print(ris["multiverso_quota_top20"].nlargest(15).to_dict())
    P("ML GEOGRAFIA"); print({k: round(v, 3) for k, v in geo.items()}, "base", round(area.value_counts(normalize=True).max(), 3)); print(fuori[fuori.area != fuori.sembra].round(2).to_string())
    P("ML STIPENDI"); print(ml.round(3)); print(migliore, imp.round(3).to_dict()); print(atteso.sort_values("scarto_pct").round(1).iloc[[0, 1, 2, 3, 4, -5, -4, -3, -2, -1]].to_string()); print(atteso.loc[MIE].round(1).to_string())
    P("VARIANTI"); print(vpos.loc[MIE].T.to_string()); print(vpos.corrwith(vpos["BASE"]).round(3).to_string())
    P("REGRESSIONE"); print(reg.round(3).to_string()); print("R2", round(m.rsquared, 3), "adj", round(m.rsquared_adj, 3), "| con area", round(m_area.rsquared, 3), "| originale", round(m_orig.rsquared, 3), "| alpha ridge", round(ridge.alpha_, 2))
    if (QUI / "giochi.py").exists() and (QUI / "confini_province.json").exists():      # facoltativi: somiglianze, distanze e quiz
        import giochi; giochi.prepara()
    if (QUI / "modello.html").exists(): import pagina; pagina.costruisci()              # solo per chi ricostruisce la pagina

"""Dati per le parti interattive: disposizione per somiglianza, distanze e quiz.
Uso: python giochi.py (dopo analisi.py, che lo richiama già). Scrive output/somiglianza.csv, output/gemelle.csv e output/quiz.json.
Codice: (c) 2026 Francesco Santoro De Vico, licenza MIT (LICENSE.txt)."""
import json, math
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent; OUT = QUI / "output"
REGIONI = {"ITC1": "Piemonte", "ITC2": "Valle d'Aosta", "ITC3": "Liguria", "ITC4": "Lombardia", "ITH1": "Trentino-Alto Adige", "ITH2": "Trentino-Alto Adige",
  "ITH3": "Veneto", "ITH4": "Friuli Venezia Giulia", "ITH5": "Emilia-Romagna", "ITI1": "Toscana", "ITI2": "Umbria", "ITI3": "Marche", "ITI4": "Lazio",
  "ITF1": "Abruzzo", "ITF2": "Molise", "ITF3": "Campania", "ITF4": "Puglia", "ITF5": "Basilicata", "ITF6": "Calabria", "ITG1": "Sicilia", "ITG2": "Sardegna"}
LUOGHI = {"Brescia": (45.539, 10.220), "Padova": (45.407, 11.877), "Torino": (45.070, 7.687), "Trento": (46.067, 11.121),
          "Milano": (45.464, 9.190), "Rossano": (39.575, 16.635), "Martina Franca": (40.704, 17.336)}
CASA = "Mensilità di stipendio per comprare casa"
def it(x, n=0): return f"{x:,.{n}f}".replace(",", "§").replace(".", ",").replace("§", ".")

# (indicatore, estremo, decimali, unità nella risposta, testo della domanda). La risposta non è scritta: la calcola il codice.
DOMANDE = [
 ("Retribuzione media dei lavoratori dipendenti", "max", 0, "€ lordi l'anno", "Qui un dipendente guadagna in media {v} euro lordi l'anno, più che in ogni altra provincia."),
 (CASA, "max", 0, "stipendi", "Per comprare 60 metri quadri in zona semicentrale qui servono {v} stipendi medi, il massimo in Italia. E non è Milano."),
 (CASA, "min", 0, "stipendi", "Per comprare 60 metri quadri in zona semicentrale qui bastano {v} stipendi medi, meno che ovunque."),
 ("Laureati e altri titoli terziari (25-39 anni)", "max", 1, "%", "Quasi una persona su due, tra 25 e 39 anni, qui ha una laurea o un titolo equivalente: il {v}%, la quota più alta."),
 ("Tasso di disoccupazione giovanile", "min", 1, "%", "Tra 15 e 24 anni la disoccupazione qui è al {v}%, la più bassa d'Italia."),
 ("Raccolta differenziata dei rifiuti urbani", "max", 1, "%", "È la provincia che differenzia meglio i rifiuti: il {v}% del totale."),
 ("Durata media dei procedimenti civili", "max", 0, "giorni", "Qui un procedimento civile dura in media {v} giorni, quasi tre anni. È l'attesa più lunga d'Italia."),
 ("Ecosistema urbano", "max", 1, "punti", "È prima nell'Ecosistema urbano di Legambiente, che misura l'ambiente nelle città."),
 ("Indice di lettura", "max", 1, "copie", "In nessun'altra provincia circola tanta carta stampata: {v} copie di giornali e riviste ogni 100 abitanti."),
 ("Indice della solitudine", "max", 1, "%", "Qui quasi una famiglia su due è fatta di una persona sola: il {v}%, la quota più alta."),
 ("Offerta culturale", "max", 0, "spettacoli", "Nel 2025 qui ci sono stati {v} spettacoli ogni mille abitanti, più che in ogni altra provincia."),
 ("Speranza di vita alla nascita", "max", 1, "anni", "Qui la speranza di vita alla nascita è la più alta d'Italia: {v} anni."),
 ("Imprese straniere", "max", 1, "%", "Più di un'impresa su tre, qui, è straniera: {v} ogni 100, il record italiano."),
 ("Quota di export sul Pil", "max", 0, "%", "Questa provincia vende all'estero beni per il {v}% del suo valore aggiunto. Nessuna esporta così tanto, in proporzione."),
 ("Ristoranti (incluse le attività di ristorazione mobile)", "max", 1, "ristoranti", "È la provincia con più ristoranti in rapporto agli abitanti: {v} ogni mille."),
 ("Indice del clima", "max", 0, "punti", "Secondo l'Indice del clima, costruito su 15 parametri, qui si sta meglio che nel resto d'Italia."),
 ("Medici specialisti", "max", 0, "specialisti", "Qui ci sono {v} medici specialisti ogni 10mila abitanti, più che ovunque."),
 ("Iscritti all'Aire", "max", 0, "iscritti", "Per ogni 100 residenti di questa provincia, altre {v} persone sono iscritte all'anagrafe degli italiani all'estero."),
 ("Aree protette", "max", 1, "%", "Qui le aree protette arrivano al {v}%, la quota più alta d'Italia."),
 ("Qualità dell'aria - Pm10", "min", 0, "µg/m³", "È la provincia con meno polveri sottili (Pm10) nell'aria: in media {v} microgrammi per metro cubo."),
]

def leggi():
    df = pd.read_csv(QUI / "20261214QDV2026001.csv"); df.columns = ["istat", "nuts", "cod", "prov", "val", "ind", "um", "anno", "fonte"]
    return df

def gradi(G):                                   # dalla mappa piana a latitudine e longitudine, tarate su sette luoghi noti
    P = np.array([G["luoghi"][k] for k in LUOGHI]); L = np.array(list(LUOGHI.values())); K = math.cos(math.radians(42))
    sy, by = np.polyfit(L[:, 0], P[:, 1], 1); sx, bx = np.polyfit(L[:, 1] * K, P[:, 0], 1)
    return [float(q) for q in (sy, by, sx * K, bx)]

def distanze_km(c, t):
    la, lo = np.radians((c[:, 1] - t[1]) / t[0]), np.radians((c[:, 0] - t[3]) / t[2])
    a = np.sin((la[:, None] - la) / 2) ** 2 + np.cos(la[:, None]) * np.cos(la) * np.sin((lo[:, None] - lo) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))

def fedelta(X, vic, m=5):                       # quota di province la cui più simile (dati completi) è tra le m più vicine nel disegno
    d = np.hypot(*(X[:, None] - X).transpose(2, 0, 1)); np.fill_diagonal(d, np.inf); o = np.argsort(d, 1)[:, :m]
    return float(np.mean([vic[i, 0] in o[i] for i in range(len(X))]))

def disponi():
    from sklearn.manifold import TSNE
    G = json.loads((QUI / "confini_province.json").read_text()); S = pd.read_csv(OUT / "pca_punteggi.csv", index_col=0); n = len(S)
    D = np.sqrt(((S.values[:, None] - S.values) ** 2).sum(2)); np.fill_diagonal(D, np.inf); vic = np.argsort(D, 1)
    geo = np.array([G["province"][c]["c"] for c in S.index], float); t = gradi(G); km = distanze_km(geo, t)
    X = TSNE(2, perplexity=18, init="pca", random_state=0).fit_transform(S.values).astype(float)
    a, b = X - X.mean(0), geo - geo.mean(0); u, _, w = np.linalg.svd(a.T @ b); X = a @ (u @ w)            # ruotata per somigliare il più possibile all'Italia vera
    X = (X - X.min(0)) / np.ptp(X, axis=0) * [620, 640]
    for _ in range(600):                        # allontana le pastiglie che si toccano
        d = X[:, None] - X; q = np.hypot(d[..., 0], d[..., 1]); np.fill_diagonal(q, 99); f = np.clip(33 - q, 0, None) / 2
        if f.max() < .05: break
        X += (d / q[..., None] * f[..., None]).sum(1) * .5
    X += [350, 370] - (X.max(0) + X.min(0)) / 2
    pd.DataFrame(X.round(1), index=S.index, columns=["x", "y"]).to_csv(OUT / "somiglianza.csv")
    g = pd.DataFrame({"provincia": np.repeat(S.index, 3), "ordine": np.tile([1, 2, 3], n), "simile": S.index[vic[:, :3].ravel()],
                      "distanza_dati": np.take_along_axis(D, vic[:, :3], 1).ravel().round(2), "km": np.take_along_axis(km, vic[:, :3], 1).ravel().round()})
    g.to_csv(OUT / "gemelle.csv", index=False)
    return {"fedelta_disegno": fedelta(X, vic), "fedelta_geografia": fedelta(geo, vic), "gradi": t}

def quiz():
    df = leggi(); V = df.pivot(index="prov", columns="ind", values="val"); reg = df.drop_duplicates("prov").set_index("prov").nuts.str[:4].map(REGIONI); fuori = []
    assert reg.notna().all() and len(reg) == 107
    for ind, verso, dec, um, testo in DOMANDE:
        s = V[ind].sort_values(ascending=verso == "min", kind="stable"); assert s.iloc[0] != s.iloc[1], f"risposta non unica: {ind}"
        assert it(s.iloc[0], dec) != it(s.iloc[1], dec) or ind == CASA, f"prime due uguali dopo l'arrotondamento: {ind}"
        r = s.index[0]; pos = V[ind].rank(ascending=verso == "min", method="min").astype(int); f = lambda x: it(x, dec) + ("%" if um == "%" else " " + um)
        meta = df[df.ind == ind].iloc[0]
        fuori.append({"t": testo.format(v=it(s.iloc[0], dec)), "r": r, "g": reg[r], "v": f(s.iloc[0]), "s": s.index[1], "sv": f(s.iloc[1]), "i": ind, "a": str(meta.anno), "p": [int(pos[c]) for c in sorted(V.index)]})
    R = [q["r"] for q in fuori]; assert len(set(R)) == len(R) == 20, R
    assert all(q["r"] != "Milano" for q in fuori if q["i"] == CASA) and V.at["Venezia", "Durata media dei procedimenti civili"] / 365 > 2.7
    (OUT / "quiz.json").write_text(json.dumps(fuori, ensure_ascii=False, indent=1), encoding="utf-8"); return fuori

def prepara():
    info = disponi(); q = quiz(); (OUT / "giochi.json").write_text(json.dumps(info), encoding="utf-8")
    print(f"giochi: disegno fedele {info['fedelta_disegno']:.3f} (geografia {info['fedelta_geografia']:.3f}), {len(q)} domande"); return info, q

if __name__ == "__main__":
    for q in prepara()[1]: print(f"- {q['t']}\n    {q['r']} ({q['g']}), {q['v']}; seconda {q['s']}, {q['sv']} [{q['a']}]")

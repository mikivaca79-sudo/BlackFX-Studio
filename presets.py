"""
BlackFX - presets
Cada preset define 10 ganancias (dB, una por banda de FREQS en eq_engine.py)
mas una ganancia extra de graves, y una descripcion corta.
"""

PRESETS = {
    "Plano":               {"bands": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],      "bass": 0,  "desc": "Sin alterar"},
    "Musica":              {"bands": [3, 2, 0, 0, -1, 0, 1, 2, 3, 3],     "bass": 2,  "desc": "Equilibrado y calido"},
    "Cine / Peliculas":    {"bands": [4, 3, 1, 0, -2, -1, 0, 2, 4, 5],    "bass": 4,  "desc": "Dialogo claro, graves de impacto"},
    "Voz / Podcast":       {"bands": [-3, -2, 0, 3, 4, 4, 3, 1, -1, -3],  "bass": -2, "desc": "Resalta la voz"},
    "Potenciar graves":    {"bands": [7, 6, 5, 2, 0, -1, -1, 0, 0, 0],    "bass": 8,  "desc": "Bajos profundos"},
    "Potenciar agudos":    {"bands": [-2, -1, 0, 0, 0, 1, 3, 5, 6, 6],    "bass": 0,  "desc": "Brillo y detalle"},
    "Juegos / FPS":        {"bands": [1, 1, 0, 0, 1, 2, 3, 4, 3, 2],      "bass": 1,  "desc": "Pasos y disparos nitidos"},
    "Rock":                {"bands": [4, 3, 2, 0, -1, 0, 2, 3, 3, 2],     "bass": 2,  "desc": "Guitarras con pegada"},
    "Jazz / Acustico":     {"bands": [2, 1, 0, 1, 2, 2, 1, 2, 2, 3],      "bass": 1,  "desc": "Calido y natural"},
    "Clasica":             {"bands": [0, 0, 0, 0, 0, 0, -1, -1, 0, 2],    "bass": 0,  "desc": "Dinamica amplia"},
    "Nocturno":            {"bands": [2, 1, 0, -1, 0, 1, 2, 3, 3, 2],     "bass": 3,  "desc": "Perfil tonal suave para escucha nocturna"},
}

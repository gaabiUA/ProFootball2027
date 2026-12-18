# v13.7.3 : phrases du GESTE du but primé par le Prix Puskas, selon le TYPE DE BUT défini dans l'animation (match_anim.ANIM_TYPES). Module volontairement autonome
# (aucun import du moteur) : partagé par players.py (description du trophée à l'attribution) et report_generator.py (la page du trophée recalcule la phrase d'après
# le but de la fiche de match FINALE : les passeurs ne sont définitifs qu'après l'attribution, donc le type de but peut y différer légèrement).
import random as _rng_mod


# v13.6.7 (déplacé ici en v13.7.3) : STYLE DU BUT PRIMÉ -- libellés du geste par TYPE DE BUT (clés = match_anim.ANIM_TYPES), tirés selon le type réellement défini dans l'animation
# du but (match_anim.shot_profile : déterministe). {d} = distance de tir en mètres. Plusieurs variantes par type pour ne pas répéter le même texte.
_PUSKAS_STYLES = {
	"build": ["au bout d'une action collective splendide, conclue d'une frappe à {d} m", "d'un mouvement collectif de toute beauté, achevé à {d} m du but"],
	"counter": ["d'une contre-attaque éclair terminée à {d} m du but", "d'un contre fulgurant, mené à toute vitesse sur plus de la moitié du terrain"],
	"cross": ["d'une reprise sur un centre millimétré, à {d} m du but"],
	"corner": ["d'une reprise sur un corner parfaitement tiré, à {d} m du but"],
	"solo": ["d'une percée en solo après avoir récupéré le ballon, conclue à {d} m du but", "d'un slalom solitaire à travers la défense, terminé à {d} m du but"],
	"long": ["d'une frappe de loin, à {d} m du but, imparable pour le gardien", "d'un missile lâché de {d} m, en pleine lucarne"],
	"through": ["d'une course en profondeur conclue à {d} m du but, en un contre un avec le gardien", "d'une accélération dans le dos de la défense, finie à {d} m du but"],
	"fk": ["d'un coup franc direct de {d} m, posé dans la lucarne", "d'un coup franc direct frappé à {d} m, hors de portée du gardien"],
	"pen": ["d'un penalty transformé avec sang-froid"],
	"gkclear": ["d'une finition après une relance longue du gardien, à {d} m du but"],
	"gkcorner": ["d'une reprise de gardien monté dans la surface adverse sur un corner repoussé"],
	"onetwo": ["d'un un-deux limpide conclu à {d} m du but", "d'un un-deux en une touche, qui a ouvert la défense en deux"],
	"triangle": ["d'un jeu en triangle à une touche de balle, conclu à {d} m du but"],
	"cutback": ["d'une passe en retrait parfaitement dosée, reprise à {d} m du but"],
	"lob": ["d'un lob délicat au-dessus du gardien sorti à sa rencontre, à {d} m du but"],
	"volley": ["d'une demi-volée soudaine, à {d} m du but"],
	"bicycle": ["d'une retournée acrobatique, à {d} m du but", "d'un ciseau retourné spectaculaire, à {d} m du but"],
	"fkhead": ["d'une tête puissante sur coup franc, à {d} m du but"],
	"fkshort": ["d'un coup franc joué court, conclu d'une frappe à {d} m du but"],
	"bomb": ["d'une frappe surpuissante, décochée à {d} m du but", "d'un boulet de canon envoyé de {d} m"],
	"curler": ["d'un enroulé lointain, à {d} m du but, qui a fini sa course au ras du poteau", "d'une frappe enroulée de {d} m dans la lucarne opposée"],
	"rebound": ["d'une reprise de rebond, à {d} m du but"],
	"olympico": ["d'un corner direct rentré sans aucune touche, à {d} m du but"],
}
# v13.6.7 : variantes « de la tête » (le profil du tir porte hd = 1 pour un centre / corner repris de la tête)
_PUSKAS_STYLES_HEAD = {
	"cross": ["d'une tête plongeante sur un centre millimétré, à {d} m du but"],
	"corner": ["d'une tête puissante sur corner, à {d} m du but"],
}



# v13.7.3 : phrase complète du geste : « d'un enroulé lointain, à 24 m du but, sur une passe de X » (ou « sans aucune passe décisive »).
#           `an` = type d'animation, `d` = distance (m), `hd` = de la tête, `assist` = passeur ou None, `seed` = graine (une même phrase pour un même but).
def geste(an, d, hd, assist, seed):
    pool = (_PUSKAS_STYLES_HEAD.get(an) if hd else None) or _PUSKAS_STYLES.get(an) or _PUSKAS_STYLES["build"]
    text = _rng_mod.Random(f"{seed}|puskas-style").choice(pool).format(d=d)
    return text + (f", sur une passe de {assist}" if assist else ", sans aucune passe décisive")

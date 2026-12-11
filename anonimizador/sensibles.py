"""Datos sensibles (Ley N.° 8968, art. 3, inc. e), datos que identifican a personas menores de edad
(Código de la Niñez y la Adolescencia, arts. 25 y 27) y números de expediente.

Estos datos no tienen una forma fija como una cédula: se reconocen por listas de términos y por frases de
contexto («padece de…», «diagnóstico de…», «de 12 años de edad»). Por eso conviene revisar la tabla.
Los términos se buscan en minúscula: así no se tacha el nombre de una ley o institución escrito con
mayúsculas («Ley de Igualdad de Oportunidades para las Personas con Discapacidad»).
"""
from __future__ import annotations

import re

from .detector import Registro

# ------------------------------------------------------------------ salud (información biomédica o genética)
SALUD = r"""
vih|sida|cáncer(?:\s+de\s+(?:mama|próstata|cuello\s+uterino|pulmón|colon|piel|estómago))?|leucemia|linfoma|tumor(?:\s+maligno)?
|diabetes(?:\s+(?:tipo\s+[12]|mellitus))?|hipertensión(?:\s+arterial)?|insuficiencia\s+(?:renal|cardíaca|cardiaca)(?:\s+crónica)?
|hemodiálisis|diálisis|cardiopatía|epilepsia|esclerosis\s+múltiple|parálisis\s+cerebral|párkinson|parkinson|alzhéimer|alzheimer
|demencia|esquizofrenia|trastorno\s+(?:bipolar|depresivo(?:\s+mayor)?|de\s+ansiedad(?:\s+generalizada)?|obsesivo[\s-]compulsivo
|de\s+estrés\s+postraumático|del\s+espectro\s+autista|límite\s+de\s+la\s+personalidad|alimentario|psicótico)
|depresión(?:\s+mayor)?|ansiedad\s+generalizada|autismo|síndrome\s+de\s+down|discapacidad\s+(?:visual|auditiva|intelectual
|cognitiva|física|psicosocial|múltiple)|ceguera|sordera|hepatitis(?:\s+[abc])?|tuberculosis|covid(?:-19)?|adicción(?:\s+a\s+\w+)?
|alcoholismo|drogadicción|farmacodependencia|embarazada|embarazo|aborto|interrupción\s+del\s+embarazo|infertilidad
|enfermedad\s+terminal|cuidados\s+paliativos|internamiento\s+psiquiátrico|intento\s+de\s+suicidio|ideación\s+suicida
|pregnant|pregnancy|hiv|aids|depression|schizophrenia|bipolar\s+disorder|enceinte|grossesse|séropositif|séropositive
"""
SIGLAS_SALUD = r"VIH|SIDA|TDAH|TEA|TOC|TEPT|EPOC|ELA|ITS|HIV|AIDS|COVID-19|COVID"
CONTEXTO_SALUD = re.compile(
    r"(?:diagnosticad[oa]s?\s+con|diagn[óo]stico\s+(?:m[ée]dico\s+)?(?:de|por|:)|padece(?:r|n)?\s+(?:de\s+)?|sufre(?:n)?\s+de|"
    r"en\s+tratamiento\s+(?:m[ée]dico\s+|psiqui[áa]trico\s+|psicol[óo]gico\s+)?(?:por|para|de)|portador(?:a)?\s+de|"
    r"diagnosed\s+with|suffers\s+from|atteint(?:e)?\s+d[e']|souffre\s+d[e'])\s*"
    r"(?P<v>[a-záéíóúñü0-9][a-záéíóúñü0-9\s-]{2,60}?)(?=[,;.)\n]|\s+(?:y\s+(?:que|por)|desde|por\s+lo|lo\s+cual|seg[úu]n|que\s))")

# ------------------------------------------------------------------ vida y orientación sexual
SEXUAL = r"""
homosexual|heterosexual|bisexual|lesbiana|gay|transgénero|transexual|mujer\s+trans|hombre\s+trans|persona\s+trans|intersexual
|no\s+binari[oa]|pareja\s+del\s+mismo\s+sexo|orientación\s+sexual\s+(?:homosexual|bisexual|heterosexual)
|trabajador(?:a)?\s+sexual|abuso\s+sexual|violación\s+(?:sexual|agravada|calificada)|delito\s+de\s+violación
|víctima\s+de\s+violación|agresión\s+sexual|relaciones\s+sexuales|infección\s+de\s+transmisión\s+sexual
"""

# ------------------------------------------------------------------ origen racial o étnico
ETNICO = r"""
indígena|afrodescendiente|afrocostarricense|bribri|cabécar|ngäbe|ngobe|maleku|brunca|boruca|térraba|teribe|huetar|chorotega
"""

# ------------------------------------------------------------------ convicciones religiosas, opiniones políticas, afiliación sindical
CONTEXTO_CREENCIAS = re.compile(
    r"(?:(?:es|era|siendo|como|por\s+ser|profesa|practica|practicante\s+de\s+la\s+religi[óo]n|de\s+religi[óo]n|"
    r"feligr[ée]s\s+de\s+la|miembro\s+de\s+la\s+iglesia|congregante\s+de\s+la)\s+)"
    r"(?P<v>cat[óo]lic[oa]|evang[ée]lic[oa]|cristian[oa]|adventista|testigo\s+de\s+jehov[áa]|mormón|mormona|"
    r"musulm[áa]n(?:a)?|jud[íi][oa]|protestante|budista|hinduista|ate[oa]|agn[óo]stic[oa]|pentecostal|"
    r"iglesia\s+[a-záéíóúñ]+(?:\s+[a-záéíóúñ]+){0,3})\b", re.I)
CONTEXTO_POLITICO = re.compile(
    r"(?:afiliad[oa]\s+(?:al|a\s+la)|militante\s+(?:del|de\s+la)|miembro\s+(?:del|de\s+la)|simpatizante\s+(?:del|de\s+la)|"
    r"dirigente\s+(?:del|de\s+la)|candidat[oa]\s+(?:del|de\s+la|por\s+el|por\s+la)|delegad[oa]\s+sindical\s+(?:del|de\s+la))\s+"
    r"(?P<v>(?:partido|sindicato|asociaci[óo]n\s+sindical|uni[óo]n)\s+[^\s,.;()]+(?:\s+[^\s,.;()]+){0,6}?)(?=[,.;)\n]|\s+(?:y|desde|en|por)\s)",
    re.I)

# ------------------------------------------------------------------ condición socioeconómica
SOCIOECONOMICO = r"""
pobreza\s+extrema|extrema\s+pobreza|situación\s+de\s+pobreza|condición\s+de\s+pobreza|situación\s+de\s+calle
|indigencia|beneficiari[oa]\s+del\s+(?:imas|IMAS)|beneficiari[oa]\s+de\s+(?:una\s+)?pensión\s+(?:del\s+régimen\s+)?no\s+contributiv[oa]
|subsidio\s+del\s+(?:imas|IMAS)|vulnerabilidad\s+socioeconómica
"""

# ------------------------------------------------------------------ personas menores de edad
EDAD = re.compile(
    r"(?<![\w-])(?P<v>(?:(?:[1-9]|1[0-7])|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|"
    r"quince|dieciséis|dieciseis|diecisiete)\s+(?:años|meses)(?:\s+de\s+edad)?)(?!\s+(?:de\s+(?:prisi[óo]n|c[áa]rcel|servicio|"
    r"laborar|trabajo|antig[üu]edad|plazo)|atr[áa]s|despu[ée]s|antes))", re.I)
MENOR_CERCA = re.compile(r"(?i)\b(?:menor(?:es)?|niñ[oa]s?|adolescentes?|hij[oa]s?|beb[ée]|lactante|estudiante|alumn[oa]|"
                         r"nieto|nieta|sobrin[oa]|persona\s+menor|child|minor|son|daughter|enfant|mineur(?:e)?|fils|fille)\b")
CENTRO_EDUCATIVO = re.compile(
    r"\b(?P<v>(?:Escuela|Colegio|Liceo|CTP|Colegio\s+T[ée]cnico\s+Profesional|Jard[íi]n\s+de\s+Niños|K[íi]nder|"
    r"Kindergarten|Unidad\s+Pedag[óo]gica|Centro\s+Educativo|Instituto|CINDEA|IPEC)"
    r"(?:\s+(?:de|del|de\s+la|Rep[úu]blica\s+de))?\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ.]*(?:\s+(?:de\s+|del\s+)?[A-ZÁÉÍÓÚÑ][\wáéíóúñ.]*){0,4})")
GRADO = re.compile(r"(?i)\bcursa(?:ba)?\s+(?:el\s+|la\s+)?(?P<v>(?:primer|segundo|tercer|cuarto|quinto|sexto|s[ée]timo|octavo|"
                   r"noveno|d[ée]cimo|und[ée]cimo|duod[ée]cimo|[1-9]°?|1[0-2]°?)\s+(?:grado|año|nivel|ciclo))\b")

# ------------------------------------------------------------------ expedientes (Poder Judicial de Costa Rica)
EXPEDIENTE = re.compile(r"(?<![\w-])\d{2}-\d{6}-\d{4}-[A-Z]{2}(?![\w-])")
CONTEXTO_PROTEGIDO = re.compile(r"(?i)violencia\s+dom[ée]stica|medidas?\s+de\s+protecci[óo]n|penal\s+juvenil|"
                                r"persona\s+menor\s+de\s+edad|\bniñ[oa]s?\b|adolescente|abuso\s+sexual|violaci[óo]n\s+(?:sexual|agravada)|"
                                r"pensi[óo]n\s+alimentaria|guarda\s+crianza|adopci[óo]n|salud\s+mental")


def _lexico(texto: str) -> str:
    return "|".join(t.strip() for t in texto.replace("\n", "").split("|") if t.strip())


def _compilar(terminos: str) -> re.Pattern:
    # en minúscula a propósito: lo que va con mayúscula inicial suele ser el título de una ley o una institución
    return re.compile(r"(?<![\wÁÉÍÓÚÑáéíóúñ])(?:" + _lexico(terminos) + r")(?![\wáéíóúñ])")


LEXICOS = [
    ("SALUD", _compilar(SALUD)),
    ("SALUD", re.compile(r"(?<![\w-])(?:" + SIGLAS_SALUD + r")(?![\w-])")),
    ("SENSIBLE", _compilar(SEXUAL)),
    ("SENSIBLE", _compilar(ETNICO)),
    ("SENSIBLE", _compilar(SOCIOECONOMICO)),
]


def detectar_sensibles(texto: str, reg: Registro) -> None:
    ocupado: list[tuple[int, int]] = []

    def tomar(tipo, s, e, exacto=True):
        if any(not (e <= a or s >= b) for a, b in ocupado):
            return None
        valor = texto[s:e].strip(" ,;:.")
        if len(valor) < 2:
            return None
        ent = reg.agregar(tipo, valor, exacto=exacto)
        if ent is not None:
            ocupado.append((s, e))
        return ent

    for rx, tipo in ((CONTEXTO_SALUD, "SALUD"), (CONTEXTO_CREENCIAS, "SENSIBLE"), (CONTEXTO_POLITICO, "SENSIBLE")):
        for m in rx.finditer(texto):
            tomar(tipo, *m.span("v"))
    for tipo, rx in LEXICOS:
        for m in rx.finditer(texto):
            tomar(tipo, *m.span())
    for m in EDAD.finditer(texto):
        ventana = texto[max(0, m.start() - 120):m.end() + 60]
        if MENOR_CERCA.search(ventana):
            tomar("EDAD_MENOR", *m.span("v"))
    for rx, tipo in ((CENTRO_EDUCATIVO, "EDUCATIVO"), (GRADO, "GRADO")):
        for m in rx.finditer(texto):
            ventana = texto[max(0, m.start() - 160):m.end() + 80]
            if MENOR_CERCA.search(ventana) and not re.search(r"(?i)metros|costado|frente\s+a|contiguo", texto[max(0, m.start() - 40):m.start()]):
                tomar(tipo, *m.span("v"), exacto=False)
    protegido = CONTEXTO_PROTEGIDO.search(texto) is not None
    for m in EXPEDIENTE.finditer(texto):
        ent = tomar("EXPEDIENTE", *m.span(), exacto=False)
        if ent is None or ent.manual:
            continue
        if protegido:
            reg.activar(ent, True)
        elif ent.valor not in reg.expedientes_vistos:
            # en un caso sin menores, violencia ni salud, el expediente suele ser útil: queda a la vista, sin tachar
            reg.activar(ent, False)
        reg.expedientes_vistos.add(ent.valor)


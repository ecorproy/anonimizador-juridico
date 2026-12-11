"""Mensajes del programa en español, inglés y francés.

El motor escribe sus avisos en español; aquí se traducen al mostrarlos. La bitácora queda en español,
porque es una constancia para el expediente costarricense.
"""
from __future__ import annotations

import re

IDIOMAS = ("es", "en", "fr")

# nombre de cada tipo de dato en las etiquetas del documento: [PERSONA 1] / [PERSON 1] / [PERSONNE 1]
TIPOS_TRADUCIDOS = {
    "en": {"PERSONA": "PERSON", "CEDULA": "ID", "CED_JURIDICA": "COMPANY ID", "DIMEX": "RESIDENCE ID",
           "PASAPORTE": "PASSPORT", "TELEFONO": "PHONE", "CORREO": "EMAIL", "CUENTA": "ACCOUNT", "TARJETA": "CARD",
           "FINCA": "PROPERTY", "PLANO": "SURVEY PLAN", "PLACA": "PLATE", "DIRECCION": "ADDRESS", "FECHA_NAC": "BIRTH DATE",
           "SEGURO_SOCIAL": "SOCIAL SECURITY", "SALUD": "HEALTH DATA", "SENSIBLE": "SENSITIVE DATA", "EDAD_MENOR": "AGE",
           "EDUCATIVO": "SCHOOL", "GRADO": "SCHOOL GRADE", "EXPEDIENTE": "CASE FILE", "IDENTIFICADOR": "NUMBER",
           "EDAD": "AGE", "RED_SOCIAL": "SOCIAL MEDIA", "CARGO": "POSITION", "DEPENDENCIA": "OFFICE", "LUGAR": "PLACE",
           "FECHA": "DATE", "OFICIO": "LETTER NO.", "DATO": "DATA"},
    "fr": {"PERSONA": "PERSONNE", "CEDULA": "N° IDENTITÉ", "CED_JURIDICA": "N° SOCIÉTÉ", "DIMEX": "TITRE DE SÉJOUR",
           "PASAPORTE": "PASSEPORT", "TELEFONO": "TÉLÉPHONE", "CORREO": "COURRIEL", "CUENTA": "COMPTE", "TARJETA": "CARTE",
           "FINCA": "PROPRIÉTÉ", "PLANO": "PLAN CADASTRAL", "PLACA": "IMMATRICULATION", "DIRECCION": "ADRESSE",
           "FECHA_NAC": "DATE DE NAISSANCE", "SEGURO_SOCIAL": "SÉCURITÉ SOCIALE", "SALUD": "DONNÉE DE SANTÉ",
           "SENSIBLE": "DONNÉE SENSIBLE", "EDAD_MENOR": "ÂGE", "EDUCATIVO": "ÉCOLE", "GRADO": "CLASSE",
           "EXPEDIENTE": "DOSSIER", "IDENTIFICADOR": "NUMÉRO", "EDAD": "ÂGE", "RED_SOCIAL": "RÉSEAU SOCIAL",
           "CARGO": "FONCTION", "DEPENDENCIA": "SERVICE", "LUGAR": "LIEU", "FECHA": "DATE", "OFICIO": "N° DE LETTRE",
           "DATO": "DONNÉE"},
}

_FRASES = [
    (r"^(.+): página leída (\d+) de (\d+)$", r"\1: page \2 of \3 read", r"\1 : page \2 sur \3 lue"),
    (r"^(.+): imagen leída (\d+) de (\d+)$", r"\1: image \2 of \3 read", r"\1 : image \2 sur \3 lue"),
    (r"^(.+): anonimizando página (\d+) de (\d+)$", r"\1: anonymizing page \2 of \3", r"\1 : anonymisation de la page \2 sur \3"),
    (r"^(.+): anonimizando imagen (\d+) de (\d+)$", r"\1: anonymizing image \2 of \3", r"\1 : anonymisation de l'image \2 sur \3"),
    (r"^(.+): leyendo texto, comentarios, metadatos e imágenes$", r"\1: reading text, comments, metadata and images",
     r"\1 : lecture du texte, des commentaires, des métadonnées et des images"),
    (r"^(.+): convirtiendo a formato actual$", r"\1: converting to a current format", r"\1 : conversion vers un format actuel"),
    (r"^Leyendo imagen interna (.+)$", r"Reading embedded image \1", r"Lecture de l'image intégrée \1"),
    (r"^Revisando (.+)$", r"Checking \1", r"Vérification de \1"),
    (r"^Buscando datos personales en (.+)$", r"Looking for personal data in \1", r"Recherche de données personnelles dans \1"),
    (r"^Búsqueda profunda en (.+)$", r"Deep search in \1", r"Recherche approfondie dans \1"),
    (r"^Búsqueda profunda$", "Deep search", "Recherche approfondie"),
    (r"^Preparando el reconocedor de nombres$", "Preparing the name recognizer", "Préparation de la reconnaissance des noms"),
    (r"^La búsqueda profunda agregó (\d+) dato\(s\) marcados como posibles\. Revíselos\.$",
     r"The deep search added \1 item(s) marked as possible. Please review them.",
     r"La recherche approfondie a ajouté \1 donnée(s) marquée(s) comme possibles. Vérifiez-les."),
    (r"^La búsqueda profunda no encontró datos nuevos\.$", "The deep search found no new data.",
     "La recherche approfondie n'a trouvé aucune nouvelle donnée."),
    (r"^Se detuvo el trabajo a pedido de la persona usuaria\.$", "The work was stopped as requested.",
     "Le travail a été arrêté à votre demande."),
    (r"^Hay un trabajo en curso\.$", "A task is already running.", "Un travail est déjà en cours."),
    (r"^Agregue al menos un documento\.$", "Add at least one document.", "Ajoutez au moins un document."),
    (r"^Primero busque los datos personales\.$", "First search for personal data.", "Recherchez d'abord les données personnelles."),
    (r"^Se convirtió de (\S+) a (\S+) con (.+) para poder leerlo\.$", r"Converted from \1 to \2 with \3 so it could be read.",
     r"Converti de \1 en \2 avec \3 pour pouvoir le lire."),
    (r"^La imagen tenía (\d+) páginas: el resultado se entrega como un solo PDF con OCR\.$",
     r"The image had \1 pages: the result is a single searchable PDF.",
     r"L'image comptait \1 pages : le résultat est un seul PDF avec OCR."),
    (r"^El PDF está protegido con contraseña\..*$", "The PDF is password-protected. Open it, remove the protection and try again.",
     "Le PDF est protégé par un mot de passe. Ouvrez-le, retirez la protection et réessayez."),
    (r"^El PDF está dañado.*$", "The PDF is damaged or is not a valid PDF.", "Le PDF est endommagé ou n'est pas un PDF valide."),
    (r"^Para leer (\S+) hace falta Microsoft Office o LibreOffice.*$",
     r"Reading \1 files requires Microsoft Office or LibreOffice on this computer.",
     r"Pour lire les fichiers \1, Microsoft Office ou LibreOffice est nécessaire sur cet ordinateur."),
    (r"^Formato (.+) no admitido\.$", r"Format \1 is not supported.", r"Le format \1 n'est pas pris en charge."),
    (r"^Página (\d+): tiene imágenes y no se pudo leer su texto.*$", r"Page \1 has images whose text could not be read.",
     r"La page \1 contient des images dont le texte n'a pas pu être lu."),
    (r"^Página (\d+): no se pudo leer el texto de sus imágenes; se usó solo el texto digital\.$",
     r"Page \1: the text in its images could not be read; only the digital text was used.",
     r"Page \1 : le texte de ses images n'a pas pu être lu ; seul le texte numérique a été utilisé."),
    (r"^Objeto incrustado no revisable: (.+)\. Revíselo a mano\.$", r"Embedded object that cannot be checked: \1. Review it by hand.",
     r"Objet intégré impossible à vérifier : \1. Vérifiez-le à la main."),
    (r"^(.+): formato no admitido$", r"\1: format not supported", r"\1 : format non pris en charge"),
]
_COMPILADAS = [(re.compile(es), en, fr) for es, en, fr in _FRASES]

GUIA = {
    "en": {"Identidad de las personas": "Identity of people", "Contacto, ubicación y bienes": "Contact, location and assets",
           "Datos sensibles": "Sensitive data", "Personas menores de edad": "Minors",
           "Violencia doméstica y casos protegidos": "Domestic violence and protected cases",
           "Identificación indirecta": "Indirect identification", "Lo que se revisa a ojo": "What must be checked by eye",
           "Supervisión humana efectiva": "Effective human oversight"},
    "fr": {"Identidad de las personas": "Identité des personnes", "Contacto, ubicación y bienes": "Contact, lieu et biens",
           "Datos sensibles": "Données sensibles", "Personas menores de edad": "Mineurs",
           "Violencia doméstica y casos protegidos": "Violence domestique et affaires protégées",
           "Identificación indirecta": "Identification indirecte", "Lo que se revisa a ojo": "Ce qu'il faut vérifier à l'œil",
           "Supervisión humana efectiva": "Supervision humaine effective"},
}
GUIA_QUE = {
    "en": {"A": "Names, ID numbers (also in the digital signature), residence IDs, passports, birth dates and identifying numbers.",
           "B": "Phones, emails, social media, addresses, properties, survey plans, plates and accounts.",
           "C": "Health, sex life and orientation, ethnic origin, religion, political opinions, union membership and socioeconomic status.",
           "D": "Any data that identifies them as authors or victims: age, school, grade.",
           "E": "Case numbers and data linked to protection orders, which are confidential.",
           "F": "Position, office, canton, dates, letter number, letterhead and logos: together they reveal who signed or received it, even with the name redacted.",
           "G": "Handwritten signatures, stamps, photos and faces, handwritten notes and badly read scanned tables. Open the result and check it before use."},
    "fr": {"A": "Noms, numéros d'identité (aussi dans la signature numérique), titres de séjour, passeports, dates de naissance et numéros identifiants.",
           "B": "Téléphones, courriels, réseaux sociaux, adresses, propriétés, plans cadastraux, plaques et comptes.",
           "C": "Santé, vie et orientation sexuelles, origine ethnique, religion, opinions politiques, appartenance syndicale et situation socio-économique.",
           "D": "Toute donnée qui les identifie comme auteurs ou victimes : âge, école, classe.",
           "E": "Numéros de dossier et données liées aux mesures de protection, qui sont confidentielles.",
           "F": "Fonction, service, canton, dates, numéro de lettre, en-tête et logos : ensemble, ils révèlent qui a signé ou reçu, même si le nom est caviardé.",
           "G": "Signatures manuscrites, cachets, photos et visages, annotations manuscrites et tableaux scannés mal lus. Ouvrez le résultat et vérifiez-le avant usage."},
}


def traducir(texto: str, idioma: str) -> str:
    if idioma == "es" or not texto:
        return texto
    for rx, en, fr in _COMPILADAS:
        if rx.match(texto):
            return rx.sub(en if idioma == "en" else fr, texto)
    return texto


def traducir_guia(guia: list[dict], idioma: str) -> list[dict]:
    if idioma == "es":
        return guia
    titulos, que = GUIA[idioma], GUIA_QUE[idioma]
    return [g | {"titulo": titulos.get(g["titulo"], g["titulo"]), "que": que.get(g["letra"], g["que"]),
                 "base": titulos.get(g["base"], g["base"])} for g in guia]

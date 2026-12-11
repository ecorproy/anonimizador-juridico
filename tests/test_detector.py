from anonimizador.detector import Registro, detectar

TEXTO = (
    "Recurrente: JUAN CARLOS PÉREZ MORA, mayor, cédula 1-1234-0567, teléfono 8888-7777, "
    "correo juancp@gmail.com. El señor Pérez Mora apeló. La señora María de los Ángeles Rodríguez Solís, "
    "cédula de identidad número uno-cero cuatro cinco seis-cero siete ocho nueve, declaró. "
    "Intereses de mora por ₡25 000 000. La Sala Constitucional, voto N.° 2019-012345, expediente "
    "26-001234-0007-CO. Cuenta CR05015202001026284066."
)


def _procesar(texto=TEXTO, estilo="etiqueta"):
    reg = Registro(estilo)
    detectar(texto, reg)
    reg.completar_variantes()
    reg.ordenar_por_aparicion(texto)
    return reg, reg.reemplazar(texto)


def test_misma_persona_misma_etiqueta():
    reg, salida = _procesar()
    assert "PÉREZ" not in salida and "Pérez" not in salida
    assert salida.count("[PERSONA 1]") == 2


def test_datos_estructurados():
    _reg, salida = _procesar()
    for dato in ("1-1234-0567", "8888-7777", "juancp@gmail.com", "CR05015202001026284066", "uno-cero cuatro"):
        assert dato not in salida


def test_conserva_texto_juridico():
    _reg, salida = _procesar()
    for texto in ("Intereses de mora", "₡25 000 000", "Sala Constitucional", "2019-012345", "26-001234-0007-CO"):
        assert texto in salida


def test_iniciales():
    _reg, salida = _procesar(estilo="iniciales")
    assert "J.C.P.M." in salida


def test_cedula_con_otro_formato_es_la_misma():
    reg, salida = _procesar("Cédula 1-1234-0567. En la planilla aparece como 112340567.")
    assert salida.count("[CÉDULA 1]") == 2


def test_ingles():
    texto = ("Plaintiff John Michael Smith, born on March 12, 1980, residing at 1234 Maple Street, Apt 5, phone "
             "(555) 123-4567, SSN 123-45-6789. Mr. Smith testified. The Court granted the motion.")
    _reg, salida = _procesar(texto)
    for dato in ("Smith", "March 12, 1980", "Maple", "555", "123-45-6789"):
        assert dato not in salida
    assert "The Court granted the motion." in salida


def test_frances():
    texto = ("Monsieur Jean-Pierre Dubois, né le 3 mars 1975, demeurant 12 rue de la Paix, 75002 Paris, téléphone "
             "06 12 34 56 78, IBAN FR76 3000 6000 0112 3456 7890 189. Attendu que M. Dubois a saisi le Tribunal.")
    _reg, salida = _procesar(texto)
    for dato in ("Dubois", "Jean-Pierre", "3 mars 1975", "rue de la Paix", "06 12", "FR76"):
        assert dato not in salida
    assert "a saisi le Tribunal" in salida


def test_datos_sensibles_y_menores():
    texto = ("El trabajador, diagnosticado con trastorno bipolar, es portador de VIH. Es evangélico y está afiliado al "
             "Sindicato de Empleados Municipales. La niña de 9 años de edad, estudiante de la Escuela República de Chile, "
             "cursa el cuarto grado. Expediente 26-001234-0186-VD por violencia doméstica.")
    _reg, salida = _procesar(texto)
    for dato in ("bipolar", "VIH", "evangélico", "Sindicato", "9 años", "Escuela", "cuarto grado", "26-001234"):
        assert dato not in salida


def test_no_tacha_titulos_de_leyes_ni_lenguaje_juridico():
    texto = ("Conforme a la Ley de Igualdad de Oportunidades para las Personas con Discapacidad y la Ley General sobre el "
             "VIH-SIDA. Su violación del deber de probidad es falta grave. Se condena a 5 años de prisión. "
             "Laboró durante 8 años. Expediente 26-001234-0007-CO.")
    _reg, salida = _procesar(texto)
    assert salida == texto


def test_oficio_con_firma_digital():
    texto = ("COR-AJ-0425-2025\nLicda.  Elisabeth Quesada Romero\nContabilidad\n"
             "Lic. Edward Cortés García\nEDWARD CORTES GARCIA (FIRMA)\nPERSONA FISICA, CPF-06-0308-0824.")
    _reg, salida = _procesar(texto)
    for dato in ("Elisabeth", "Quesada", "Cortés", "CORTES", "0308"):
        assert dato not in salida
    assert "COR-AJ-0425-2025" in salida and "Contabilidad" in salida


def test_busqueda_profunda_identificacion_indirecta():
    from anonimizador.profunda import busqueda_profunda
    texto = ("Subproceso Asuntos Jurídicos\nCOR-AJ-0001-2025\nViernes 07 de marzo de 2025.\nSeñor\n"
             "Lic. Arnoldo Barahona Cortés\nAlcalde Municipal\nMunicipalidad del Cantón de Escazú\n"
             "La Municipalidad de Escazú no puede transferir. El Director Regional de Educación intervendrá.")
    reg = Registro()
    detectar(texto, reg)
    busqueda_profunda(texto, reg)
    reg.completar_variantes()
    salida = reg.reemplazar(texto)
    for dato in ("Subproceso", "COR-AJ-0001-2025", "07 de marzo", "Barahona", "Alcalde", "Escazú"):
        assert dato not in salida
    assert "El Director Regional de Educación intervendrá." in salida
    assert reg.tachar_imagenes


def test_ida_y_vuelta_con_ia():
    from anonimizador.restaurar import restaurar_texto, tabla_de_registro
    texto = "Recurrente: Juan Carlos Pérez Mora, cédula 1-1234-0567."
    reg, salida = _procesar(texto)
    respuesta_ia = salida.replace("[PERSONA 1]", "PERSONA 1").replace("[CÉDULA 1]", "[Cedula 1]")
    restaurado, cambios = restaurar_texto(respuesta_ia, tabla_de_registro(reg))
    assert restaurado == texto and cambios == 2


def test_etiquetas_en_frances():
    reg = Registro(idioma="fr")
    texto = "Monsieur Jean-Pierre Dubois, téléphone 06 12 34 56 78."
    detectar(texto, reg)
    assert reg.reemplazar(texto) == "Monsieur [PERSONNE 1], téléphone [TÉLÉPHONE 1]."

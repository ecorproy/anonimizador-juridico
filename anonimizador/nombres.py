"""Listas de apoyo para reconocer nombres de personas en textos jurídicos costarricenses.

Todas las palabras se guardan sin tildes y en minúscula; la comparación se hace con
`normalizar()` del módulo detector.
"""

NOMBRES_PILA = set("""
aaron abel abigail abraham adela adelaida adolfo adrian adriana agustin aida alba alberto alejandra
alejandro alex alexander alexandra alexis alfonso alfredo alicia alina alison allan alma alonso alvaro
amalia amanda amelia america ana anabel anabelle analia andrea andres andy angel angela angelica
anibel anita antonella antonia antonio araceli ariana ariel armando arnoldo arturo astrid aurora
axel barbara beatriz benjamin berta bernal bernardo blanca brandon brenda briana bryan camila
camilo candida carina carla carlos carmen carol carolina catalina cecilia celia cesar christian
christopher cindy cinthia clara claudia claudio concepcion consuelo cristian cristina cristobal
cynthia daisy dalia damaris damian daniel daniela danilo dario david dayana debora delia diana
diego dilan dixon dolores domingo dora douglas duilio edgar edith edson eduardo edwin edward elena
eliana elias elisabeth elizabeth elisa lisbeth lizeth elsa elvia emanuel emilia emilio emily enrique ericka erick ernesto esteban
estefania estela ester esther eugenia eva evelyn ezequiel fabian fabio fabiola federico felipe
felix fernanda fernando fiorella flor francisca francisco freddy gabriel gabriela gaudy gerardo
german gilberto gina giovanni gisela giselle gloria graciela greivin guadalupe guillermo gustavo
hannia hazel hector heidy helen henry hernan hilda horacio hugo humberto ignacio ileana ingrid
irene iris isaac isabel isabella ismael itzel ivan ivania ivonne jacqueline jaime javier jazmin
jean jeannette jennifer jenny jeremy jessica jesus jimena joaquin joel johan johanna johnny jonathan
jorge jose josefa josefina joseph josue juan juana julia julian juliana julio karen karina karla
karol katherine kattia keilor kendall kenneth kevin laura leonardo leticia lidia liliana lilliam
lisbeth lizbeth lorena lorenzo lourdes lucas lucia luis luisa luz magaly manuel manuela marcela
marcia marco marcos margarita maria mariana mariano maribel maricela mariela marilyn mario marisol
marjorie marlene marta martha martin mateo matias mauricio maureen mayra melissa mercedes michael
miguel milena minor miriam moises monica nancy natalia nataly nathalie nelson nicolas nidia noemi
norma olga oliver olman omar orlando oscar pablo paola patricia paula paulina pedro priscilla
rafael ramiro ramon randall raquel raul rebeca reina ricardo roberto rocio rodolfo rodrigo
rolando roman ronald rosa rosario roxana ruben ruth sandra santiago sara sebastian sergio sharon
silvia sofia sonia stephanie susana tatiana teresa tomas valeria valentina vanessa vera veronica
vicente victor victoria virginia viviana walter wendy william xinia yamileth yanina yendry yesenia
yolanda zaida zulay
abigail alan albert alice amy andrew angela anna anthony arthur ashley barbara benjamin betty brian
bruce carol catherine charles charlotte christine christopher cynthia daniel deborah dennis donald
donna dorothy douglas edward elizabeth emily emma eric ethan frank gary george gregory harold harry
heather helen henry jack jacob james janet jason jeffrey jennifer jerry jessica john jonathan joseph
joshua joyce judith julie justin karen katherine kathleen keith kelly kenneth kevin kimberly larry
laura lawrence linda lisa margaret mark mary matthew megan melissa michael michelle nancy nathan
nicholas nicole olivia pamela patrick paul peter rachel raymond rebecca richard robert roger ronald
ruth ryan samantha samuel sandra sarah scott sharon shirley stephen steven susan teresa thomas
timothy tyler victoria virginia walter wayne william
adele adrien agnes alain alexandre amelie anais andre anne antoine arnaud aurelie baptiste benoit
bernard brigitte camille caroline catherine cecile celine chantal charlotte christelle christian
christophe claire claude clement corinne damien delphine denis didier dominique elise emilie
emmanuel eric etienne fabien fabrice florence francois francoise frederic gerard gilles guillaume
helene herve hugo isabelle jacques jean jeanne jerome josette julien laurence laurent lea lucas
luc lucie manon marc marcel marie marine martine mathieu maxime michel monique nathalie nicolas
odile olivier pascal patrice philippe pierre quentin raphael remi renee rene sebastien serge simone
sophie stephane sylvie thierry thibault valerie veronique vincent virginie yann yves
""".split())

APELLIDOS = set("""
abarca acosta acuna aguero aguilar alfaro alpizar alvarado alvarez angulo arauz araya arce arguedas
arias artavia azofeifa badilla barahona barboza barquero barrantes benavides bermudez blanco bolanos
bonilla brenes calderon calvo camacho campos carballo cardenas carmona carranza carrillo carvajal
cascante castillo castro cespedes chacon chaves chavarria chinchilla cordero corrales cortes cubero
cubillo delgado diaz duarte duran elizondo espinoza esquivel fallas fernandez flores fonseca gamboa
garcia garita garro gomez gonzalez granados guerrero gutierrez guzman hernandez herrera hidalgo
jara jimenez leiva leon lobo lopez loria madrigal marin martinez mata matarrita mejia mena mendez
mesen meza miranda molina monge montero montoya mora morales morera munoz murillo naranjo navarro
nunez obando ortega ortiz oviedo pacheco paniagua peraza perez picado pineda porras prendas quesada
quiros ramirez ramos retana rivas rivera robles rodriguez rojas romero rosales ruiz saenz salas
salazar sanabria sanchez sancho sandi segura sequeira sibaja solano solis soto torres trejos ugalde
ulate umana valenciano valerio valverde vargas vasquez vega venegas vilchez villalobos vindas
viquez zamora zeledon zuniga zumbado
smith johnson williams brown jones miller davis wilson anderson taylor thomas moore jackson white
harris thompson clark lewis robinson walker young allen king wright scott hill green adams baker
nelson carter mitchell roberts turner phillips campbell parker evans edwards collins stewart morris
murphy cook rogers morgan cooper peterson bailey reed kelly howard cox ward richardson watson brooks
wood james bennett gray hughes price sanders myers long ross foster
martin bernard dubois durand leroy moreau simon laurent lefebvre michel garcia david bertrand roux
vincent fournier morel girard andre mercier dupont lambert bonnet francois legrand garnier faure
rousseau blanc guerin muller henry roussel nicolas perrin morin mathieu clement gauthier dumont
lopez fontaine chevalier robin masson sanchez gerard nguyen boyer denis lemaire duval joly gautier
roger roche roy noel meyer lucas meunier jean perez marchand dufour blanchard marie barbier brun
dumas brunet schmitt leroux colin fernandez pierre renard arnaud rolland caron aubert giraud
leclerc vidal bourgeois renaud lemoine picard gaillard philippe leclercq lacroix fabre dupuis
olivier rodriguez da silva hubert louis charles guillot riviere le gall guillaume adam rey moulin
gonzalez berger lecomte menard fleury deschamps carpentier julien benoit paris maillard marchal
aubry vasseur leblanc remy
""".split())

# Palabras que empiezan con mayúscula en textos jurídicos y que nunca son parte de un nombre de persona.
NO_NOMBRE = set("""
a al ante bajo con contra de del desde durante en entre hacia hasta mediante para por segun sin
sobre tras y e o u el la los las lo un una unos unas este esta estos estas ese esa eso aquel aquella
su sus mi mis que quien cual cuyo cuya se le les no si ni tambien asi pues como cuando donde
sala constitucional primera segunda tercera tribunal tribunales juzgado juez jueza magistrado magistrada
contencioso administrativo administrativa civil penal laboral familia agrario hacienda corte suprema
justicia poder judicial ejecutivo legislativo asamblea municipalidad municipal concejo alcaldia
alcalde alcaldesa vicealcalde vicealcaldesa regidor regidora sindico sindica proveeduria departamento
area direccion unidad oficina seccion despacho ministerio procuraduria contraloria defensoria
republica costa rica estado nacional general constitucion politica codigo ley leyes reglamento
decreto ejecutivo articulo articulos inciso considerando considerandos resultando resultandos
por tanto voto sentencia resolucion expediente recurso amparo habeas corpus accion
inconstitucionalidad consulta dictamen oficio acuerdo sesion ordinaria extraordinaria acta
licenciado licenciada licda lic doctor doctora dr dra ingeniero ingeniera ing master msc mba
senor senora sr sra srta don dona usted ustedes
banco nacional caja costarricense seguro social instituto ice ccss ins inder imas pani tse
registro civil publico propiedad catastro hospital clinica escuela colegio universidad iglesia
parque plaza calle avenida barrio residencial condominio urbanizacion edificio torre
enero febrero marzo abril mayo junio julio agosto setiembre septiembre octubre noviembre diciembre
lunes martes miercoles jueves viernes sabado domingo
san santa santo
caso asunto referencia ref atentamente estimado estimada senores notifiquese comuniquese tel telefono
correo fax nombre nombres cedula monto actor actora testigo demandado demandada recurrente fecha hora
firma firmado sello visto bueno nota notas anexo prueba pruebas hechos pretension fundamento derecho
peticion conclusion conclusiones resumen introduccion capitulo titulo seccion pagina total
the of and in on at to for by with from as is was be this that these those which whereas therefore
pursuant hereby herein court courts supreme superior district circuit county state states united
america american federal section article act code law laws plaintiff plaintiffs defendant defendants
petitioner respondent appellant appellee claimant judge justice honorable hon attorney attorneys counsel
esq esquire mr mrs ms miss mister sir madam re dear sincerely yours exhibit page case no number order
motion judgment ruling opinion agreement contract party parties company inc llc ltd corp corporation
department city town street avenue road january february march april may june july august september
october november december monday tuesday wednesday thursday friday saturday sunday
le les un une des du et ou au aux sur dans avec cour tribunal conseil etat francaise cassation appel
chambre civile sociale criminelle loi arret jugement ordonnance monsieur madame mademoiselle maitre
mme mlle greffier avocat avocate demandeur demanderesse defendeur defenderesse requerant requerante
societe sas sarl janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre
lundi mardi mercredi jeudi vendredi samedi dimanche attendu vu considerant dispositif motifs
""".split())

# Provincias, cantones y distritos frecuentes: impiden que «vecino de Santa Ana» se lea como persona.
LUGARES = set("""
alajuela cartago heredia guanacaste puntarenas limon escazu desamparados puriscal tarrazu aserri
mora goicoechea alajuelita vazquez coronado acosta tibas moravia montes oca turrubares dota curridabat
perez zeledon leon cortes grecia atenas naranjo palmares poas orotina carlos zarcero sarchi upala
los chiles guatuso rio cuarto paraiso union jimenez turrialba alvarado oreamuno guarco barva
belen flores pablo rafael isidro domingo sarapiqui liberia nicoya cruz bagaces carrillo canas
abangares tilaran nandayure hojancha esparza buenos aires osa quepos golfito coto brus parrita
garabito pococi siquirres talamanca matina guacimo pavas uruca hatillo tirrases guadalupe
""".split())

# Palabras que, escritas solas, podrían ser un apellido pero también una palabra común:
# como variante suelta de un nombre se exigen con mayúscula inicial.
APELLIDO_PALABRA_COMUN = {"mora", "paz", "cruz", "luz", "rosa", "flores", "campos", "montes", "rivera",
                          "leon", "blanco", "castillo", "vega", "ramos", "robles", "salas", "soto", "torres",
                          "lobo", "mata", "arce", "jara", "calvo", "duarte"}

TRATAMIENTOS = (r"(?:se[ñn]ora?|sr\.?|sra\.?|srta\.?|do[ñn]a|don|lic(?:da)?\.?|licenciad[oa]|"
                r"dr\.?|dra\.?|doctor(?:a)?|ing\.?|ingenier[oa]|m\.?sc\.?|m[aá]ster|prof(?:esor(?:a)?)?\.?|"
                r"mr\.?|mrs\.?|ms\.?|miss|mister|madam|sir|judge|justice|attorney|counsel|"
                r"monsieur|madame|mademoiselle|mme\.?|mlle\.?|ma[îi]tre|(?-i:Me|M\.))")

ROLES = (r"(?:amparad[oa]|recurrente|actor(?:a)?|demandad[oa]|imputad[oa]|ofendid[oa]|v[ií]ctima|testigo|"
         r"denunciante|denunciad[oa]|trabajador(?:a)?|servidor(?:a)?|funcionari[oa]|apelante|coadyuvante|"
         r"perit[oa]|solicitante|gestionante|interesad[oa]|investigad[oa]|petente|patrocinad[oa]|"
         r"menor|occis[oa]|fallecid[oa]|causante|heredero|heredera|albacea|arrendatari[oa]|propietari[oa]|"
         r"plaintiff|defendant|petitioner|respondent|appellant|appellee|claimant|witness|employee|tenant|"
         r"landlord|deceased|victim|accused|minor|"
         r"demandeur|demanderesse|d[ée]fendeur|d[ée]fenderesse|requ[ée]rante?|intim[ée]e?|appelante?|t[ée]moin|"
         r"pr[ée]venue?|victime|salari[ée]e?|locataire|bailleur|mineure?|d[ée]funte?)")

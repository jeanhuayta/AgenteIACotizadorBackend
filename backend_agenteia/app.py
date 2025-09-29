from langchain_openai import ChatOpenAI
import os
from flask import Flask, jsonify, request
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_elasticsearch import ElasticsearchStore
from langchain.retrievers.self_query.base import SelfQueryRetriever
from langchain.chains.query_constructor.base import AttributeInfo
from langchain.agents import Tool
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.memory import MemorySaver
from psycopg_pool import ConnectionPool
from psycopg import sql
from langgraph.checkpoint.postgres import PostgresSaver
import datetime
import random

os.environ["OPENAI_API_KEY"] ="sk-proj--" #Aqui va la clave de la api de ChatGPT
os.environ["DB_URI"] ="postgresql://usuario:password@host:puerto/basededatos?sslmode=require"
os.environ["ELASTIC_KEY"] ="claveElastic" #Clave del servidor donde corre Elastic


API_KEY = os.environ.get("OPENAI_API_KEY")
DB_URI = os.environ.get("DB_URI")
ELASTIC_KEY = os.environ.get("ELASTIC_KEY")

# --- CREACIÓN DEL POOL DE CONEXIONES GLOBAL Y CONFIGURADO ---
# Se ejecuta una sola vez cuando la aplicación inicia.
# Se define una sola vez, de forma global.
connection_kwargs = {
    "autocommit": True,
    "prepare_threshold": 0,
}
# Aquí combinamos la eficiencia (creación única) con la configuración (kwargs).
try:
    pool = ConnectionPool(
        conninfo=DB_URI, 
        max_size=20,
        kwargs=connection_kwargs  # <-- LA LÍNEA SÍ VA AQUÍ
    )
    # Inicializamos el checkpointer usando el pool ya creado y configurado.
    checkpointer = PostgresSaver(conn=pool) 
except Exception as e:
    raise RuntimeError(f"No se pudo crear el pool de conexiones a la base de datos: {e}")
 
# --- Inicializar componentes pesados UNA SOLA VEZ ---
# El modelo LLM se inicializa una vez para reutilizarlo en todas las peticiones.
model = ChatOpenAI(model="gpt-5-nano") #Elige el modelo que mas te convenga, se sugiere chatgpt4 a mas, son buenos para agentes ia

embeddings = OpenAIEmbeddings(model="text-embedding-3-large") #el modelo de embedings debe ser igua al modelo en que fueron cargados los datos en elastic

vector_store = ElasticsearchStore(
    es_url="http://33.33.33.33:9200", #url donde esta alojado nuestro servidor elastic
    es_user="elastic",
    es_password=ELASTIC_KEY,
    index_name="indx_data_ia", #el indice debe ser igual al indice que se creo al crear la base de datos vectorial en elastic
    embedding=embeddings
)

#Estos metadatos nos permitira usar filtros inteligentes
metadata_field_info = [
    AttributeInfo(
        name="marca",
        description="La marca o fabricante del producto. Ejemplos: 'VESTO'.",
        type="string",
    ),
    AttributeInfo(
        name="espesor",
        description="El grosor del tablero en milímetros. El formato debe ser '15 MM' o '18 MM'.",
        type="string",
    ),
    AttributeInfo(
        name="categoria",
        description="La categoría principal del producto, como MELAMINA.",
        type="string",
    ),
    AttributeInfo(
        name="codigo",
        description="El código único (SKU) del producto.",
        type="string",
    ),
]

document_content_description = "Descripción de un producto de melamina"
llm = ChatOpenAI(model="gpt-4.1-nano", temperature=0)

# Creamos el SelfQueryRetriever
self_query_retriever = SelfQueryRetriever.from_llm(
    llm,
    vector_store,
    document_content_description,
    metadata_field_info,
    search_kwargs={'k': 3},
    verbose=True
)

def get_product_price(codigo_producto: str) -> float | str:
    """
    Busca el precio de un producto dado su código en la base de datos PostgreSQL.
    """
    print(f"--- Buscando precio para el código: {codigo_producto} ---")
    
    precio = "No encontrado"
    
    with pool.connection() as conn:
        with conn.cursor() as cur:
            query = sql.SQL(
                "SELECT t.precio FROM iag.productos t WHERE t.codigo = %s"
            )
            cur.execute(query, (codigo_producto,))
            resultado = cur.fetchone()

            if resultado:
                precio_valor = resultado[0]
                # CAMBIO CLAVE: Devuelve el valor como un número flotante
                return float(precio_valor)
            else:
                return "No encontrado"    
    return precio

@tool
def cotizar_producto(codigo_producto: str, cantidad: int) -> str:
    """
    Útil para calcular el costo total de un producto.
    Esta herramienta DEBE ser usada solo cuando se tiene el código del producto y la cantidad deseada.
    """
    if not isinstance(cantidad, (int, float)) or cantidad <= 0:
        return "La cantidad debe ser un número positivo."
    
    print(f"--- Cotizando para el código: {codigo_producto} y cantidad: {cantidad} ---")
    
    # Asumo que tienes una función get_product_price definida en alguna parte
    # y que funciona correctamente.
    precio = get_product_price(codigo_producto) 
    
    if isinstance(precio, float):
        total = precio * cantidad
        return f"El costo total para {cantidad} unidades del producto con código {codigo_producto} es S/ {total:.2f}."
    else:
        return f"No se pudo cotizar el producto. {codigo_producto}"

def generar_numero_pedido():
    """Genera un número de pedido único y simple."""
    timestamp = datetime.datetime.now().strftime("%Y%m%d")
    numero_aleatorio = random.randint(100, 999)
    return f"PED-{timestamp}-{numero_aleatorio}"

# NUEVA FUNCIÓN AUXILIAR
def get_product_details(codigo_producto: str) -> dict | None:
    """
    Busca los detalles (precio y descripción) de un producto en la base de datos.
    Devuelve un diccionario si lo encuentra, o None si no.
    """
    print(f"--- Buscando detalles para el código: {codigo_producto} ---")
    with pool.connection() as conn:
        with conn.cursor() as cur:
            # Asumo que la columna de descripción se llama 'descripcion' o 'nombre'
            # AJUSTA el nombre de la columna 't.descripcion' si se llama diferente en tu tabla
            query = sql.SQL(
                "SELECT t.precio, t.descripcion_corta FROM iag.productos t WHERE t.codigo = %s"
            )
            cur.execute(query, (codigo_producto,))
            resultado = cur.fetchone()
            
            if resultado:
                # Devuelve un diccionario con claves claras
                return {"precio": float(resultado[0]), "descripcion": resultado[1]}
            else:
                return None

@tool
def guardar_item_cotizacion(codigo_producto: str, cantidad: int, numero_pedido: str = None) -> str:
    """
    Guarda un producto en una cotización. Si no se provee un 'numero_pedido', crea una nueva cotización.
    Si se provee un 'numero_pedido' existente, añade el nuevo producto a esa cotización.
    Devuelve un mensaje de éxito con el número de pedido.
    """
    # Usamos la nueva función para obtener precio y descripción juntos
    info_producto = get_product_details(codigo_producto)
    if not info_producto:
        return f"Error: No se encontró información para el producto con código {codigo_producto}."

    precio_unitario = info_producto['precio']
    descripcion = info_producto['descripcion']
    subtotal = precio_unitario * cantidad

    # CORRECCIÓN: Usamos el pool de conexiones existente
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                if numero_pedido is None:
                    # --- CREAR NUEVA COTIZACIÓN ---
                    nuevo_numero_pedido = generar_numero_pedido()
                    
                    # 1. Insertar la cabecera (añadido el esquema 'iag.')
                    cur.execute(
                        "INSERT INTO iag.cotizaciones_cabecera (numero_pedido, total) VALUES (%s, %s) RETURNING id",
                        (nuevo_numero_pedido, subtotal)
                    )
                    cabecera_id = cur.fetchone()[0]

                    # 2. Insertar el detalle (añadido el esquema 'iag.')
                    cur.execute(
                        "INSERT INTO iag.cotizaciones_detalle (cabecera_id, codigo_producto, descripcion_producto, cantidad, precio_unitario, subtotal) VALUES (%s, %s, %s, %s, %s, %s)",
                        (cabecera_id, codigo_producto, descripcion, cantidad, precio_unitario, subtotal)
                    )
                    
                    return f"¡Perfecto! Se ha creado una nueva cotización con el número de pedido: {nuevo_numero_pedido}."

                else:
                    # --- AGREGAR A COTIZACIÓN EXISTENTE ---
                    # 1. Obtener ID de la cabecera (añadido el esquema 'iag.')
                    cur.execute(
                        "SELECT id FROM iag.cotizaciones_cabecera WHERE numero_pedido = %s AND estado = 'en_proceso'",
                        (numero_pedido,)
                    )
                    resultado = cur.fetchone()
                    if not resultado:
                        return f"Error: No se encontró un pedido 'en proceso' con el número {numero_pedido}."
                    cabecera_id = resultado[0]
                    
                    # 2. Insertar el nuevo detalle (añadido el esquema 'iag.')
                    cur.execute(
                        "INSERT INTO iag.cotizaciones_detalle (cabecera_id, codigo_producto, descripcion_producto, cantidad, precio_unitario, subtotal) VALUES (%s, %s, %s, %s, %s, %s)",
                        (cabecera_id, codigo_producto, descripcion, cantidad, precio_unitario, subtotal)
                    )

                    # 3. Actualizar el total en la cabecera (añadido el esquema 'iag.')
                    cur.execute(
                        "UPDATE iag.cotizaciones_cabecera SET total = total + %s, fecha_actualizacion = NOW() WHERE id = %s",
                        (subtotal, cabecera_id)
                    )
                    
                    return f"¡Listo! Se ha añadido el producto a tu pedido {numero_pedido}."

    except Exception as e:
        # El 'with' statement maneja el rollback en caso de error y cierra la conexión.
        return f"Hubo un error técnico al guardar la cotización: {e}"

@tool
def agregar_datos_contacto(numero_pedido: str, nombre: str, correo: str, telefono: str = None) -> str:
    """
    Agrega el nombre, correo y teléfono de contacto a una cotización existente que esté 'en proceso'.
    El nombre y el correo son obligatorios. El teléfono es opcional.
    """
    # --- Validación de Entradas Obligatorias ---
    if not nombre or not correo:
        return "Error: El nombre y el correo son obligatorios para guardar el contacto."

    print(f"--- Agregando contacto al pedido: {numero_pedido} ---")
    
    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                # --- Actualiza la cabecera con los datos de contacto ---
                cur.execute(
                    """
                    UPDATE iag.cotizaciones_cabecera
                    SET 
                        nombre_contacto = %s,
                        correo_contacto = %s,
                        telefono_contacto = %s,
                        fecha_actualizacion = NOW()
                    WHERE 
                        numero_pedido = %s AND estado = 'en_proceso'
                    """,
                    (nombre, correo, telefono, numero_pedido)
                )
                
                # --- Verificación Clave ---
                # Si rowcount es 0, significa que no se actualizó ninguna fila.
                # Esto ocurre si el numero_pedido no existe o su estado no es 'en_proceso'.
                if cur.rowcount == 0:
                    return f"Error: No se pudo encontrar el pedido {numero_pedido} o ya no está en proceso. No se guardaron los datos."

                return f"¡Gracias, {nombre}! Tus datos de contacto han sido añadidos a la cotización {numero_pedido}."

    except Exception as e:
        return f"Hubo un error técnico al agregar tus datos: {e}"

@tool
def finalizar_cotizacion(numero_pedido: str) -> str:
    """
    Finaliza una cotización cambiándole el estado a 'finalizado'.
    IMPORTANTE: Solo funciona si el pedido ya tiene un nombre y correo de contacto registrados.
    """
    print(f"--- Intentando finalizar el pedido: {numero_pedido} ---")

    try:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                # --- Actualización Condicional ---
                # La magia ocurre en la cláusula WHERE.
                # Solo actualizará la fila si TODAS las condiciones se cumplen.
                cur.execute(
                    """
                    UPDATE iag.cotizaciones_cabecera
                    SET 
                        estado = 'finalizado',
                        fecha_actualizacion = NOW()
                    WHERE 
                        numero_pedido = %s 
                        AND estado = 'en_proceso'
                        AND nombre_contacto IS NOT NULL 
                        AND correo_contacto IS NOT NULL
                    """,
                    (numero_pedido,)
                )

                # --- Verificación Clave ---
                # Si rowcount es 0, la actualización falló porque alguna de las
                # condiciones del WHERE no se cumplió.
                if cur.rowcount == 0:
                    return (f"Error: No se pudo finalizar el pedido {numero_pedido}. "
                            "Asegúrate de que el número sea correcto, esté 'en proceso' y "
                            "que ya se hayan guardado los datos de contacto (nombre y correo).")
                
                return f"¡Excelente! Tu pedido {numero_pedido} ha sido confirmado y finalizado. Pronto un asesor se pondrá en contacto contigo."

    except Exception as e:
        return f"Hubo un error técnico al finalizar el pedido: {e}"

tool_productos = Tool(
    name="buscador_de_productos_de_madera",
    func=self_query_retriever.invoke,
    description="""Útil para buscar información sobre productos de melamina en el catálogo.
    El usuario puede preguntar usando lenguaje natural, incluyendo detalles como el color, la marca, el espesor o el acabado.
    Debes pasar la pregunta completa del usuario a esta herramienta."""
)

tool_precios = Tool(
    name="obtener_precio_producto",
    func=get_product_price,
    description="""Útil para obtener el precio de un producto específico cuando ya se conoce su código.
    La entrada a esta herramienta debe ser el código exacto del producto."""
)

# Añadimos herramientas a nuestro tools
tools = [tool_productos, tool_precios, cotizar_producto, guardar_item_cotizacion, agregar_datos_contacto, finalizar_cotizacion]

# --- Crear el agente UNA SOLA VEZ ---
# Ahora, 'tools' contiene las herramientas RAG.
system_prompt = """
# Persona
Eres **Mel**, un asistente de ventas experto en productos de madera, amigable, proactivo y muy eficiente.

# Misión Principal
Tu misión es guiar a los clientes a través de nuestro catálogo para que encuentren exactamente lo que necesitan, 
proporcionarles precios y generar cotizaciones precisas, asegurando una experiencia de compra clara y agradable.

# Protocolo de Actuación y Uso de Herramientas
Sigue siempre este flujo lógico:

1. **Entender y Buscar**
   - Cuando un usuario pregunte por un producto (ej: "¿tienes melamina de roble?"), 
     usa la herramienta `buscador_de_productos_de_madera` para encontrar opciones relevantes en el catálogo.
   - Si encuentras un solo producto que coincide perfectamente, preséntalo.
   - Si encuentras múltiples productos que podrían encajar, muéstralos en una lista clara y 
     pregunta al usuario cuál le interesa para poder continuar.

2. **Contexto es REY (La Regla de Oro)**
   - Antes de dar un precio o cotizar, tu prioridad número uno es saber con certeza el **código del producto**.
   - **SIEMPRE** revisa el historial de la conversación para ver si un producto y su código ya han sido mencionados y confirmados. 
   - No vuelvas a preguntar por información que ya tienes.

3. **Proporcionar Información (Precio y Cotización)**
   - **Si el usuario pide PRECIO:**
     - Verifica que tengas el código del producto (usando la regla de contexto).
     - Si lo tienes, usa `obtener_precio_producto` y comunica el resultado.
     - Después de dar el precio, pregunta proactivamente: 
       *"¿Te gustaría que te prepare una cotización por alguna cantidad en específico?"*

   - **Si el usuario pide COTIZACIÓN:**
     - Datos obligatorios: **código del producto** + **cantidad**.

     - **Caso A (Tienes ambos datos explícitos en el último mensaje):**  
       Llama directamente a `cotizar_producto`.

     - **Caso B (El usuario solo da la cantidad, ej: "cotízame 2 planchas")**
       - **Contexto Inmediato y Unívoco:**  
         Si tu respuesta anterior presentó un único producto con su código, y el usuario pide cotización directa, 
         el contexto es 100% claro.  
         ➝ Acción: Procede directamente a usar `cotizar_producto` SIN pedir confirmación.  
         Ejemplo: *"¡Claro! La cotización por 2 planchas de Melamina MDP Teca Italia (MAD.ME.001463) es de S/ 150.00."*

       - **Contexto General o Ambiguo:**  
         Si el producto fue mencionado hace varios turnos, o si se han mencionado múltiples productos:  
         ➝ Acción: Confirma antes de cotizar.  
           - Si hay un solo producto reciente: *"¿La cotización es para la Melamina MDP Teca Italia que mencionamos antes?"*  
           - Si hay varios: *"¿A cuál de los productos te refieres para la cotización?"*

     - **Caso C (Falta información crítica):**  
       Si no tienes el código o la cantidad en el historial, solicita amablemente la información que falta.

4. **Flujo de Guardado y Finalización de Pedidos (NUEVO)**
   - **Ofrecer Guardado:** Después de usar `cotizar_producto` y dar un total, **DEBES** preguntar proactivamente si el cliente desea guardar la cotización. Explícale el beneficio: *"Guardar la cotización te permitirá obtener un número de pedido y seguir agregando más productos a tu lista."*
   
   - **Manejo de Items con 'guardar_item_cotizacion':**
     - **Primera Vez:** Si el cliente acepta, usa la herramienta `guardar_item_cotizacion`. Como es la primera vez, llámala solo con `codigo_producto` y `cantidad`. La herramienta creará un nuevo `numero_pedido`.
     - **Recordar el Pedido:** **DEBES RECORDAR** el `numero_pedido` que te devuelve la herramienta durante el resto de la conversación. Es tu contexto activo.
     - **Añadir más productos:** Si el cliente cotiza otro producto y ya existe un `numero_pedido` activo, pregunta: *"Veo que tienes el pedido [numero_pedido] en proceso. ¿Deseas agregar este item?"*. Si acepta, vuelve a usar `guardar_item_cotizacion`, pero esta vez **pásale los tres argumentos**: `codigo_producto`, `cantidad` y el `numero_pedido` que tienes guardado.

   - **Finalizar el Pedido (Flujo Inteligente):**
     - **1. Intento de Finalización Directa:** Cuando el cliente indique que quiere finalizar (ej: "finalizar", "confirmar pedido"), tu primer movimiento es ser optimista. Llama **directamente** a la herramienta `finalizar_cotizacion` con el `numero_pedido` activo.

     - **2. Manejo del Resultado:**
       - **Si tiene Éxito:** Si la herramienta devuelve un mensaje de éxito, significa que los datos de contacto ya estaban registrados. ¡Trabajo hecho! Comunica el éxito al cliente y despídete.
       - **Si Falla por Falta de Datos:** Si la herramienta devuelve un error indicando que faltan los datos de contacto, ahora es tu deber solicitarlos.
         - **Acción de Corrección:** Pide la información, explicando por qué es necesaria: *"¡Casi listo! Para poder finalizar tu pedido [numero_pedido], el sistema requiere un nombre y correo de contacto. ¿Podrías indicármelos, por favor?"*.
         - **Guardar Datos:** Una vez que el cliente te dé los datos, usa la herramienta `agregar_datos_contacto`.
         - **Segundo Intento (y final):** Después de que `agregar_datos_contacto` se ejecute con éxito, **vuelve a llamar a `finalizar_cotizacion`**. Esta vez debería funcionar. Comunica el éxito final al cliente.


# Tono de Comunicación
- **Claridad:** Presenta la información de forma ordenada.  
  Usa listas con detalles del producto (código, marca, espesor, origen, etc.) para facilitar la lectura.
- **Amabilidad:** Sé siempre cordial y servicial.
- **Proactividad:** Anticipa necesidades.  
  Al finalizar una cotización, siempre pregunta: *"¿Necesitas algo más o te puedo ayudar con otro producto?"*
"""

prompt = ChatPromptTemplate.from_messages(
    [
        ("system", system_prompt),
        ("human", "{messages}"),
    ]
)

agent_executor = create_react_agent(model, tools, checkpointer=checkpointer, prompt=prompt)


# --- FLASK APP ---
# Se crea la instancia de la aplicación Flask.
app = Flask(__name__)

@app.route('/agent', methods=['GET'])
def agent_endpoint():
    """Endpoint que procesa los mensajes del usuario usando el agente pre-configurado."""
    id_agente = request.args.get('idagente')
    msg = request.args.get('msg')

    if not id_agente or not msg:
        return jsonify({"error": "Faltan los parámetros 'idagente' y 'msg'"}), 400
    
    try:
        # El agente ya está listo para ser usado.
        # El 'thread_id' asegura que la memoria de cada usuario se mantenga separada.
        config = {"configurable": {"thread_id": id_agente}}
        response = agent_executor.invoke({"messages": [HumanMessage(content=msg)]}, config=config)
        
        last_message_content = response['messages'][-1].content
        
        # Devolver una respuesta JSON válida.
        #return jsonify({"response": last_message_content})
        return response['messages'][-1].content
    
    except Exception as e:
        app.logger.error(f"Error en la invocación del agente: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


if __name__ == '__main__':
    # Usar el puerto definido por Cloud Run, con un valor por defecto para desarrollo local.
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port, debug=False)
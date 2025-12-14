from flask import Flask, render_template, request, jsonify
import hashlib
import json
import datetime
# Criptografía
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes
# MongoDB
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
from bson.objectid import ObjectId

app = Flask(__name__)


try:
    client = MongoClient('localhost', 27017, serverSelectionTimeoutMS=2000)
    client.server_info()
    db = client['certiblock_db']
    coleccion = db['titulos_universitarios']
    print("✅ MONGODB CONECTADO")
except ConnectionFailure:
    print("❌ ERROR: MongoDB no está corriendo.")

# blockchain
private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
public_key = private_key.public_key()

class BlockchainManager:
    def __init__(self):
        if coleccion.count_documents({}) == 0:
            self.crear_genesis()

    def crear_genesis(self):
        genesis = {
            "indice": 0,
            "timestamp": str(datetime.datetime.now()),
            "datos_alumno": { "sistema": "BLOQUE GÉNESIS" },
            "hash_anterior": "0" * 64,
            "hash_bloque": "0" * 64,
            "firma_digital": "ORIGEN"
        }
        coleccion.insert_one(genesis)

    def calcular_hash(self, indice, datos, hash_anterior):
        bloque_str = json.dumps({"idx": indice, "data": datos, "prev": hash_anterior}, sort_keys=True, default=str)
        return hashlib.sha256(bloque_str.encode()).hexdigest()

    def obtener_ultimo(self):
        ultimo = coleccion.find_one(sort=[("indice", -1)])
        if not ultimo: # Por si borraron todos, recrear genesis
            self.crear_genesis()
            return coleccion.find_one(sort=[("indice", -1)])
        return ultimo

    def registrar_titulo(self, nombre, carrera):
        ultimo = self.obtener_ultimo()
        nuevo_indice = ultimo['indice'] + 1
        
        info_alumno = {
            "nombre": nombre,
            "carrera": carrera,
            "institucion": "Unidad Autonoma de Tecnologías",
            "fecha": datetime.datetime.now().strftime("%Y-%m-%d")
        }

        # Firma RSA
        datos_bytes = json.dumps(info_alumno).encode()
        firma = private_key.sign(
            datos_bytes,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256()
        )

        # Hash Blockchain
        nuevo_hash = self.calcular_hash(nuevo_indice, info_alumno, ultimo['hash_bloque'])

        documento = {
            "indice": nuevo_indice,
            "timestamp": datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "datos_alumno": info_alumno,
            "hash_anterior": ultimo['hash_bloque'],
            "hash_bloque": nuevo_hash,
            "firma_digital": firma.hex()
        }
        coleccion.insert_one(documento)
        
        resp = documento.copy()
        resp['_id'] = str(resp['_id']) # Convertir ID a texto para el frontend
        
        return {
            "bloque": resp,
            "protocolos": {
                "transporte": "HTTPS / TLS 1.3",
                "db": "MongoDB",
                "firma": "RSA-2048",
                "integridad": "SHA-256"
            }
        }

sistema = BlockchainManager()



@app.route('/')
def index():
    return render_template('index.html')

@app.route('/generar_certificado', methods=['POST'])
def generar():
    datos = request.json
    return jsonify(sistema.registrar_titulo(datos['nombre'], datos['carrera']))



@app.route('/obtener_historial', methods=['GET'])
def historial():
    # Traemos todos los titulos (menos el genesis) ordenados por fecha
    cursor = coleccion.find({"indice": {"$gt": 0}}).sort("indice", -1)
    lista = []
    for doc in cursor:
        doc['_id'] = str(doc['_id']) # Convertir ObjectId a string
        lista.append(doc)
    return jsonify(lista)

@app.route('/eliminar_certificado/<id_mongo>', methods=['DELETE'])
def eliminar(id_mongo):
    try:
        coleccion.delete_one({"_id": ObjectId(id_mongo)})
        return jsonify({"mensaje": "Eliminado correctamente"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000, ssl_context='adhoc')
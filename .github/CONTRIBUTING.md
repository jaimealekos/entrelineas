# Contribuciones

## Entorno

El programa está en `app/`; todas las órdenes se lanzan desde ahí.

```bash
cd app
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
cp config.example.yaml config.local.yaml   # modo mock por defecto
python -m scripts.seed
uvicorn app.main:app --reload
```

## Requisitos de un PR

- Pruebas en verde: `python -m pytest -q`.
- Estilo del código circundante. Comentarios y mensajes en castellano.
- Cambio en un adaptador de agencia: indicar qué se comprobó contra el servicio real.
- Cambio de comportamiento: actualizar `README.md`, `docs/manual.md`,
  `docs/CHANGELOG.md` y `app/config.example.yaml`.
- Cambio en el logotipo: `python -m scripts.letrero` rehace el letrero del README.

## Adaptadores

Dependen de la maqueta y las API de terceros (AP, Reuters, Getty/AFP), sujetas a
cambio sin aviso. Avería: issue con el error y, si es posible, el fragmento de
HTML/JSON modificado.

Uso sujeto a los términos de servicio de cada agencia. Reuters requiere cuenta
propia.

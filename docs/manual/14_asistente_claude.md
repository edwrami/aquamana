# Conectar el asistente con Claude (servicio pagado)

## Importante: Claude se paga
Claude es un servicio de la empresa Anthropic que **cobra por uso**: cada pregunta cuesta según la cantidad de texto que procesa. Se paga con tarjeta de crédito, comprando saldo por adelantado en la consola de Anthropic. Una pregunta normal cuesta pocos centavos de dólar; consultas largas cuestan más. Recomendamos fijar un **límite de gasto mensual**. Si no se configura Claude, SIAA usa un modelo local gratuito, menos preciso.

## Paso 1: crear la cuenta
1. En el navegador entre a `console.anthropic.com`.
2. Pulse **Sign up** y regístrese con el correo de la empresa. Confirme el correo.

## Paso 2: pagar saldo
1. En la consola entre a **Billing** (facturación).
2. Registre la tarjeta de crédito de la empresa y compre saldo (por ejemplo USD 20 para empezar).
3. En **Limits** fije un límite mensual de gasto.

## Paso 3: crear la clave
1. Entre a **API Keys** y pulse **Create Key**.
2. Póngale el nombre «SIAA» y pulse crear.
3. Copie la clave (empieza por `sk-ant-`). **Solo se muestra una vez**: no la envíe por correo ni la publique.

## Paso 4: ponerla en SIAA
1. Entre a SIAA con un usuario administrador.
2. En el menú, abajo, abra **Sistema → Conectar asistente (Claude)**.
3. Pegue la clave, deje «Automático», esfuerzo «Medio» y pulse **Guardar y probar**. Debe decir «Claude: conexión correcta».

## Paso 5: usarlo
En el menú **Asistente** escriba preguntas en lenguaje normal. Las respuestas dicen abajo si respondió Claude o el modelo local. Cada consulta queda en el historial para revisar el uso.

## Controlar el gasto
- En la consola de Anthropic, **Usage** muestra cuánto se ha gastado.
- En SIAA, **Asistente → historial** muestra cuántas palabras procesó cada pregunta.
- El esfuerzo «Bajo» es más barato; «Alto» más preciso y costoso.
- Para dejar de pagar, borre la clave en la consola de Anthropic o escoja «Solo modelo local».

## Modelo local (gratis, sin internet)
1. En el computador servidor entre a `ollama.com/download`, descargue Ollama para Windows e instálelo como cualquier programa (Siguiente, Siguiente, Instalar).
2. En SIAA abra **Sistema → Conectar asistente (Claude)**, deje como modelo local `qwen2.5:7b`, marque **Descargar ahora el modelo local** y pulse **Guardar**.
3. La descarga (unos 5 GB) tarda varios minutos según el internet. Cuando termine, el asistente responde aunque no haya internet.

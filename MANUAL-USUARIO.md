# TuFutFem MX — Manual de Usuario
## Guía para personas sin conocimientos técnicos

---

## ¿Qué es este sitio?

TuFutFem MX es un portal web de fútbol femenil mexicano. Muestra noticias en tiempo real, resultados de partidos, videos y contenido editorial sobre la Liga MX Femenil y la Selección Nacional.

---

## Parte 1 — Abrir el sitio en tu computadora (modo prueba)

Si quieres ver el sitio **sin necesidad de internet ni servidor**, haz doble clic sobre el archivo:

```
tufutfemmx.html
```

El sitio se abrirá en tu navegador. Las noticias se cargarán automáticamente desde Google News. Esta es la forma más fácil de probar que todo funciona.

> ⚠️ En este modo, los videos del canal de YouTube no aparecen porque requieren el servidor. Las noticias y el diseño completo sí funcionan.

---

## Parte 2 — Cómo actualizar el contenido editorial

El sitio tiene dos tipos de contenido:

| Tipo | Cómo se actualiza |
|---|---|
| **Noticias** (lista de artículos, ticker) | Automático — se actualiza cada 5 minutos desde Google News |
| **Editorial** (hero, Liga MX strip, Selección Nacional) | Manual — tienes que editar el archivo HTML |

### Para cambiar el artículo principal (hero)

1. Abre `tufutfemmx.html` con un editor de texto (Notepad en Windows, TextEdit en Mac, o Visual Studio Code).
2. Busca el texto: `Tigres Femenil destrona a Chivas`
3. Reemplaza el título, el extracto y la categoría con la historia que quieras destacar.
4. Guarda el archivo y recarga el navegador.

### Para cambiar las 4 tarjetas de Liga MX Femenil

1. Busca el comentario `<!-- ─── LIGA MX FEMENIL STRIP` en el archivo.
2. Cada tarjeta tiene esta estructura:
   ```html
   <div class="liga-card-cat">Tabla General</div>
   <div class="liga-card-title">Tigres Femenil, líderes invictos...</div>
   <div class="liga-card-date">16 Jun 2025</div>
   ```
3. Cambia solo el texto entre las etiquetas `>texto aquí<`.

---

## Parte 3 — Configurar los resultados en vivo (SofaScore)

SofaScore muestra los marcadores reales de los partidos. Para activarlo:

**Paso 1:** Ve a [sofascore.com](https://www.sofascore.com) y busca "Liga MX Femenil".

**Paso 2:** Haz clic en el torneo. Mira la URL en tu navegador. Se verá algo así:
```
sofascore.com/tournament/football/mexico/liga-mx-femenil/1234
```
El número al final (ejemplo: `1234`) es el **ID del torneo**.

**Paso 3:** Haz clic en el torneo de la temporada actual. La URL ahora tendrá dos números:
```
sofascore.com/tournament/football/mexico/liga-mx-femenil/1234/season/5678
```
El segundo número (ejemplo: `5678`) es el **ID de la temporada**.

**Paso 4:** Abre `tufutfemmx.html` y busca estas líneas al inicio del script:
```javascript
sofascore: {
    tournamentId: 'FIND_IN_URL',
    seasonId:     'FIND_IN_URL',
```

Reemplaza `'FIND_IN_URL'` con tus números:
```javascript
sofascore: {
    tournamentId: '1234',
    seasonId:     '5678',
```

**Paso 5:** Guarda y recarga. Los resultados aparecerán en el panel lateral.

---

## Parte 4 — Gestionar suscriptores del newsletter

Actualmente el formulario del newsletter confirma la suscripción visualmente pero **no envía los emails a ningún lado**. Para hacerlo funcional sin programar:

**Opción fácil (recomendada): Usar Mailchimp**

1. Crea una cuenta gratuita en [mailchimp.com](https://mailchimp.com)
2. Crea una "Audience" (lista de contactos)
3. Ve a "Signup forms" → "Embedded forms" → copia el `action` del formulario
4. En `tufutfemmx.html`, busca el `<form id="newsletter-form"` y agrega el atributo `action="TU-URL-DE-MAILCHIMP"`

Mailchimp también tiene integración directa sin código si usas sus formularios alojados.

---

## Parte 5 — Cómo se ve en celular

El sitio es completamente responsivo. Funciona en teléfonos, tablets y computadoras. No necesitas hacer nada especial; se adapta solo.

Para probar en celular sin publicarlo:
1. Abre el sitio en tu computadora
2. Presiona `F12` (DevTools)
3. Haz clic en el ícono de celular (arriba izquierda de DevTools)
4. Elige un dispositivo de la lista (iPhone, Pixel, etc.)

---

## Parte 6 — Preguntas frecuentes

**¿Las noticias son reales?**
Sí. Se toman de Google News en español, filtradas por "Liga MX Femenil", "Selección Mexicana Femenil" y "Fútbol Femenil México". Se actualizan cada 5 minutos.

**¿Por qué aparecen cuadros de colores en lugar de fotos en las noticias?**
Google News no incluye imágenes en su feed gratuito. Los cuadros de color son placeholders intencionales. Para mostrar imágenes reales, se requiere una base de datos y programación adicional (ver pasos avanzados en la guía técnica).

**¿Puedo agregar publicidad?**
Sí. Google AdSense es la opción más sencilla. Registra el sitio en [adsense.google.com](https://adsense.google.com), copia el código del anuncio, y pégalo en el HTML donde quieras que aparezca.

**¿Cómo cambio los colores?**
Al inicio del archivo HTML hay una sección `<style>` con variables de color:
```css
--pink:  #E5197B;
--navy:  #091550;
--cyan:  #00C8EC;
```
Cambia los valores hexadecimales por los colores que prefieras. [colorpicker.me](https://colorpicker.me) te ayuda a elegir.

**¿Puedo tener varios idiomas?**
El sitio está en español. Para agregar inglés se requiere duplicar el contenido o usar una librería de traducción (tarea de programador).

**¿Quién puede ver el sitio ahora mismo?**
Solo tú, en tu computadora. Para que lo vea el mundo, necesitas publicarlo en internet (ver guía de despliegue).

---

## Parte 7 — Contacto y soporte

Para cambios técnicos avanzados, consulta `DEPLOYMENT-GUIDE.md` o contacta al desarrollador a través de los canales del proyecto.

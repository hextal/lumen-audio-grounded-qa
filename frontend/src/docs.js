// Swagger UI is bundled from npm rather than loaded from a CDN, so the API
// reference works offline and inside the container with no external requests.
import SwaggerUI from 'swagger-ui-dist/swagger-ui-es-bundle.js'
import 'swagger-ui-dist/swagger-ui.css'

import './docs.css'

SwaggerUI({
  url: '/openapi.yaml',
  dom_id: '#swagger',
  deepLinking: true,
  defaultModelsExpandDepth: -1, // the schemas are inlined in the responses already
  tryItOutEnabled: true,
})

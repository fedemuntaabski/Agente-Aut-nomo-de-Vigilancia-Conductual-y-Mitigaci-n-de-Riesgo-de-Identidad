import { useLocation } from 'react-router-dom'

/** Muestra la ruta actual: permite afirmar navegaciones en los tests de paginas. */
function Ubicacion() {
  return <output data-testid="ubicacion">{useLocation().pathname}</output>
}

export default Ubicacion

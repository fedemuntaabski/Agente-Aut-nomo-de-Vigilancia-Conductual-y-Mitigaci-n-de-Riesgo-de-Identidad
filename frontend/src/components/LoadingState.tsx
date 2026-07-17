function LoadingState({ label = 'Cargando...' }: { label?: string }) {
  return <p className="py-8 text-center text-sm text-slate-500">{label}</p>
}

export default LoadingState

import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Activity, ArrowRight, Calculator, CheckCircle2, LoaderCircle, RotateCcw, ShieldAlert } from 'lucide-react'
import { Link } from 'react-router'
import { useInstallation } from '../../app/InstallationContext'
import { Badge } from '../../components/ui/Badge'
import { InstallationReadError } from '../../services/installations'
import { SessionError } from '../../services/session'
import { compareSolar, readSimulationProfile, type SolarComparison, type SolarConditions, type SimulationProfile } from '../../services/solar-simulation'

type Draft = { poa_w_m2: string, ambient_temperature_c: string, wind_speed_m_s: string }
const referenceExample: Draft = { poa_w_m2: '800', ambient_temperature_c: '25', wind_speed_m_s: '1' }
const scenarioExample: Draft = { poa_w_m2: '600', ambient_temperature_c: '35', wind_speed_m_s: '1' }
const fields = [
  { key: 'poa_w_m2', title: 'Ensoleillement POA', unit: 'W/m²', min: 0, max: 1400 },
  { key: 'ambient_temperature_c', title: 'Température ambiante', unit: '°C', min: -25, max: 45 },
  { key: 'wind_speed_m_s', title: 'Vitesse du vent', unit: 'm/s', min: 0, max: 50 },
] as const
const format = (value: number) => new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }).format(value)

function conditions(draft: Draft): SolarConditions {
  const values = Object.fromEntries(fields.map(field => {
    const value = draft[field.key].trim(), number = Number(value)
    if (!value || !Number.isFinite(number) || number < field.min || number > field.max) throw new Error(`${field.title} : renseignez une valeur entre ${field.min} et ${field.max} ${field.unit}.`)
    return [field.key, number]
  }))
  return values as SolarConditions
}

function errorMessage(cause: unknown): string {
  if (cause instanceof InstallationReadError || cause instanceof SessionError) {
    if (cause.kind === 'unauthenticated') return 'Reconnectez-vous puis sélectionnez votre installation.'
    if (cause.kind === 'forbidden') return 'Votre compte ne dispose pas des droits nécessaires sur cette installation.'
    if (cause instanceof InstallationReadError && cause.code === 'SIMULATION_PROFILE_CHANGED') return 'Le profil a changé. Actualisez les paramètres avant de relancer.'
    if (cause.kind === 'invalid_response') return 'Le résultat reçu est incohérent. Aucun chiffre de simulation n’est affiché.'
    return 'Le moteur est indisponible ou occupé. Actualisez les paramètres et réessayez.'
  }
  return cause instanceof Error ? cause.message : 'Le calcul n’a pas pu être réalisé.'
}

function ConditionsFields({ title, prefix, value, change, busy }: { title: string, prefix: string, value: Draft, change: (value: Draft) => void, busy: boolean }) {
  return <fieldset className="solar-conditions"><legend>{title}</legend><p>Conditions choisies pour cet essai.</p>
    {fields.map(field => <label key={field.key} htmlFor={`${prefix}-${field.key}`}>{field.title}<span>{field.unit}</span>
      <input id={`${prefix}-${field.key}`} type="number" min={field.min} max={field.max} step="any" required disabled={busy}
        value={value[field.key]} onChange={event => change({ ...value, [field.key]: event.target.value })} />
    </label>)}
  </fieldset>
}

function Results({ value }: { value: SolarComparison }) {
  const a = value.reference, b = value.scenario, scale = Math.max(a.ac_limit_kw, b.ac_limit_kw)
  return <section className="panel solar-results" aria-labelledby="solar-result-title" aria-live="polite">
    <div className="scenario-heading"><div><span className="solar-section-eyebrow">ESTIMATION DE PRODUCTION</span><h2 id="solar-result-title">Comparaison de la production estimée</h2><p>Même profil matériel · puissance instantanée en kW.</p></div><Badge tone="blue">Expérimental</Badge></div>
    <div className="solar-power-grid"><div><span>Référence · puissance AC</span><strong>{format(a.ac_power_kw)} <small>kW</small></strong><p>{format(a.inputs.poa_w_m2)} W/m² · {format(a.inputs.ambient_temperature_c)} °C</p></div>
      <div><span>Scénario · puissance AC</span><strong>{format(b.ac_power_kw)} <small>kW</small></strong><p>{format(b.inputs.poa_w_m2)} W/m² · {format(b.inputs.ambient_temperature_c)} °C</p></div>
      <div className="solar-power-delta"><span>Écart scénario − référence</span><strong>{value.delta_ac_kw > 0 ? '+' : ''}{format(value.delta_ac_kw)} <small>kW</small></strong><p>{value.delta_ac_percent === null ? 'Écart relatif non défini : référence nulle.' : `${value.delta_ac_percent > 0 ? '+' : ''}${format(value.delta_ac_percent)} % par rapport à la référence`}</p></div></div>
    <div className="solar-comparison-bars" aria-label="Comparaison des puissances AC estimées">{[{ label: 'Référence', result: a }, { label: 'Scénario', result: b }].map(({ label, result }) => <div key={label}><span>{label}</span><div className="solar-bar-track"><div style={{ width: `${Math.max(0, Math.min(100, result.ac_power_kw / scale * 100))}%` }} /></div><strong>{format(result.ac_power_kw)} kW</strong></div>)}</div>
    <div className="solar-result-table-wrap"><table className="solar-result-table"><thead><tr><th>Grandeur calculée</th><th>Référence</th><th>Scénario</th></tr></thead><tbody>
      <tr><th>Température des cellules estimée</th><td>{format(a.estimated_cell_temperature_c)} °C</td><td>{format(b.estimated_cell_temperature_c)} °C</td></tr>
      <tr><th>Puissance DC avant pertes</th><td>{format(a.dc_power_kw)} kW</td><td>{format(b.dc_power_kw)} kW</td></tr>
      <tr><th>Puissance DC après pertes</th><td>{format(a.dc_after_losses_kw)} kW</td><td>{format(b.dc_after_losses_kw)} kW</td></tr>
      <tr><th>Limite AC du profil</th><td>{format(a.ac_limit_kw)} kW</td><td>{format(b.ac_limit_kw)} kW</td></tr>
      <tr><th>Écrêtage par l’onduleur équivalent</th><td>{a.inverter_clipped ? 'Oui' : 'Non'}</td><td>{b.inverter_clipped ? 'Oui' : 'Non'}</td></tr>
    </tbody></table></div>
    <p className="solar-result-note"><CheckCircle2 size={18} />Calcul exécuté sur les conditions ci-dessus. Ce résultat ne constitue ni une mesure réelle, ni une confirmation de panne. Aucune énergie en kWh n’est déduite d’un seul instant.</p>
  </section>
}

function CalculatorWorkspace({ site, name }: { site: string, name: string }) {
  const [profile, setProfile] = useState<SimulationProfile | null>(null), [profileError, setProfileError] = useState(''), [attempt, setAttempt] = useState(0)
  const [reference, setReference] = useState<Draft>(referenceExample), [scenario, setScenario] = useState<Draft>(scenarioExample)
  const [accepted, setAccepted] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState(''), [result, setResult] = useState<SolarComparison | null>(null)
  const pending = useRef<AbortController | null>(null)
  const resultAnchor = useRef<HTMLDivElement | null>(null)
  useEffect(() => { if (result) resultAnchor.current?.scrollIntoView({ behavior: 'auto', block: 'start' }) }, [result])
  useEffect(() => { const controller = new AbortController(); setProfile(null); setProfileError(''); setResult(null); setAccepted(false)
    readSimulationProfile(site, controller.signal).then(value => { if (!controller.signal.aborted) setProfile(value) }).catch(cause => { if (!controller.signal.aborted) setProfileError(errorMessage(cause)) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [site, attempt])
  function edit(which: 'reference' | 'scenario', value: Draft) { setResult(null); setError(''); if (which === 'reference') setReference(value); else setScenario(value) }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!profile || busy) return
    let a: SolarConditions, b: SolarConditions
    try { a = conditions(reference); b = conditions(scenario); if (!accepted) throw new Error('Acceptez le caractère expérimental du calcul.') }
    catch (cause) { setError(errorMessage(cause)); return }
    const controller = new AbortController(); pending.current?.abort(); pending.current = controller; setBusy(true); setError(''); setResult(null)
    try { const value = await compareSolar(site, profile, a, b, accepted, controller.signal); if (!controller.signal.aborted) setResult(value) }
    catch (cause) { if (!controller.signal.aborted) setError(errorMessage(cause)) }
    finally { if (!controller.signal.aborted) setBusy(false) }
  }
  function reset() { pending.current?.abort(); setBusy(false); setReference(referenceExample); setScenario(scenarioExample); setAccepted(false); setResult(null); setError('') }
  return <div id="solar-calculator" className="solar-calculator">
    <section className="panel solar-calculator-panel"><div className="scenario-heading"><div><span className="solar-section-eyebrow"><Calculator size={16} /> SIMULATION AGRÉGÉE · PVDAQ 2107</span><h2>Comparer deux conditions météo</h2><p>{name} · conditions de référence et scénario à comparer.</p></div><Badge tone="amber">Profil expérimental</Badge></div>
      {!profile && !profileError && <p className="solar-loading" role="status"><LoaderCircle size={20} /> Vérification du profil et de ses sources…</p>}
      {profileError && <div className="solar-calculation-error" role="alert"><p>{profileError}</p><button className="text-button" onClick={() => setAttempt(value => value + 1)}>Actualiser les paramètres</button><Link className="text-button" to="/connexion">Vérifier la connexion</Link></div>}
      {profile && <><div className="solar-profile-notice"><ShieldAlert size={22} /><p><strong>Cohérence du profil vérifiée, précision sur site à confirmer.</strong> Les pertes, le rendement et la limite AC sont des hypothèses. La technologie de cellule indiquée dans PVDAQ diffère de celle du catalogue CEC.</p></div>
        <form className="solar-calculation-form" onSubmit={submit}><div className="solar-condition-pair">
          <ConditionsFields title="Référence" prefix="reference" value={reference} busy={busy} change={value => edit('reference', value)} />
          <ConditionsFields title="Scénario" prefix="scenario" value={scenario} busy={busy} change={value => edit('scenario', value)} />
        </div><label className="solar-experimental-accept"><input type="checkbox" checked={accepted} required disabled={busy} onChange={event => setAccepted(event.target.checked)} /><span>J’utilise ce calcul à titre expérimental, avec les hypothèses affichées.</span></label>
          <div className="scenario-actions"><button className="button button-primary" type="submit" disabled={!accepted || busy}>{busy ? <LoaderCircle size={18} className="diagnostic-spinner" /> : <Calculator size={18} />}{busy ? 'Calcul en cours…' : 'Lancer la simulation'}</button><button className="text-button" type="button" disabled={busy} onClick={reset}><RotateCcw size={16} /> Réinitialiser</button></div>
        </form>{error && <p className="solar-calculation-error" role="alert">{error}</p>}
        <details className="solar-profile-details"><summary>Paramètres, sources et limites du profil</summary><div className="solar-profile-facts"><span>{profile.hardware.module_count.toLocaleString('fr-FR')} modules</span><span>{profile.hardware.inverter_count} onduleurs</span><span>{format(profile.parameters.dc_nameplate_w / 1000)} kW DC</span><span>{format(profile.parameters.ac_nameplate_w / 1000)} kW AC de limite candidate</span></div>
          <p>Pertes DC supposées : {format(profile.parameters.dc_loss_fraction * 100)} % · rendement nominal de conversion supposé : {format(profile.parameters.inverter_nominal_efficiency * 100)} %.</p>
          <p>Modèles : NOCT-SAM pour la température, PVWatts pour la conversion DC/AC · pvlib {profile.pvlib_version}.</p>
          <ul>{profile.limitations.map(limit => <li key={limit}>{limit}</li>)}</ul><p>Profil : {profile.profile_id} · empreinte {profile.profile_sha256.slice(0, 12)}.</p>
          <p><a href="https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.pvsystem.pvwatts_dc.html" target="_blank" rel="noreferrer">Consulter la méthode de calcul <ArrowRight size={14} /></a></p>
        </details></>}
    </section><div ref={resultAnchor} className="solar-results-anchor">{result && <Results value={result} />}</div>
  </div>
}

export function SolarCalculator() {
  const { installation, checking } = useInstallation()
  if (checking) return <section className="panel solar-calculator-panel"><p role="status">Vérification de l’installation…</p></section>
  if (!installation) return <section className="panel solar-calculator-panel"><div className="solar-profile-notice"><Activity size={22} /><div><h2>Choisissez une installation autorisée</h2><p>Connectez-vous puis sélectionnez PVDAQ pour accéder au calcul expérimental.</p><Link className="button button-primary" to="/connexion">Choisir mon installation <ArrowRight size={16} /></Link></div></div></section>
  return <CalculatorWorkspace key={installation.id} site={installation.id} name={installation.name} />
}

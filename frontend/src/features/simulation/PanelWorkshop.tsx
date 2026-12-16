import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Calculator, LoaderCircle, ShieldAlert } from 'lucide-react'
import { Link } from 'react-router'
import { useInstallation } from '../../app/InstallationContext'
import { Badge } from '../../components/ui/Badge'
import { InstallationReadError } from '../../services/installations'
import { panelIds, readPanelProfile, comparePanels, type PanelComparison, type PanelEffects, type PanelId, type PanelProfile } from '../../services/panel-simulation'
import type { SolarConditions } from '../../services/solar-simulation'

const format = (n: number, digits = 3) => new Intl.NumberFormat('fr-FR', { maximumFractionDigits: digits }).format(n)
const fields = [{ key: 'poa_w_m2', label: 'Ensoleillement POA', unit: 'W/m²', min: 0, max: 1400 },
  { key: 'ambient_temperature_c', label: 'Température ambiante', unit: '°C', min: -25, max: 45 },
  { key: 'wind_speed_m_s', label: 'Vitesse du vent', unit: 'm/s', min: 0, max: 50 }] as const
type Props = { onEffectsChange: (value: PanelEffects) => void }
const defaults = { poa_w_m2: '800', ambient_temperature_c: '25', wind_speed_m_s: '1' }
function message(cause: unknown) {
  if (cause instanceof InstallationReadError) {
    if (cause.kind === 'unauthenticated' || cause.kind === 'forbidden') return 'Reconnectez-vous avec un compte autorisé sur cette installation.'
    if (cause.code === 'SIMULATION_PROFILE_CHANGED') return 'Le profil a changé. Actualisez les paramètres.'
    if (cause.kind === 'invalid_response') return 'Résultat incohérent : aucun chiffre n’est présenté.'
    return 'Le moteur est indisponible ou occupé. Réessayez dans un instant.'
  }
  return cause instanceof Error ? cause.message : 'Le calcul a échoué.'
}

function Workshop({ site, onEffectsChange }: Props & { site: string }) {
  const [profile, setProfile] = useState<PanelProfile | null>(null), [attempt, setAttempt] = useState(0)
  const [draft, setDraft] = useState(defaults), [shade, setShade] = useState(false), [shadeId, setShadeId] = useState<PanelId>('P1'), [amount, setAmount] = useState('50')
  const [disconnect, setDisconnect] = useState(false), [disconnectId, setDisconnectId] = useState<PanelId>('P1')
  const [accepted, setAccepted] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState(''), [result, setResult] = useState<PanelComparison | null>(null)
  const pending = useRef<AbortController | null>(null), anchor = useRef<HTMLDivElement | null>(null)
  useEffect(() => { const controller = new AbortController(); setProfile(null); setError(''); setResult(null); setAccepted(false)
    readPanelProfile(site, controller.signal).then(p => { if (!controller.signal.aborted) setProfile(p) }).catch(e => { if (!controller.signal.aborted) setError(message(e)) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [site, attempt])
  useEffect(() => { onEffectsChange({ shadedPanelId: shade ? shadeId : null, shadingPercent: shade && amount.trim() && Number.isFinite(Number(amount)) ? Math.max(0, Math.min(100, Number(amount))) : 0,
    disconnectedPanelId: disconnect ? disconnectId : null }) }, [shade, shadeId, amount, disconnect, disconnectId, onEffectsChange])
  useEffect(() => { if (result) anchor.current?.scrollIntoView({ behavior: 'auto', block: 'start' }) }, [result])
  function edit(action: () => void) { action(); setResult(null); setError('') }
  async function submit(event: FormEvent) {
    event.preventDefault(); if (!profile || !accepted || busy) return
    try {
      const weather = Object.fromEntries(fields.map(f => { const text = draft[f.key].trim(), n = Number(text)
        if (!text || !Number.isFinite(n) || n < f.min || n > f.max) throw new Error(`${f.label} : valeur entre ${f.min} et ${f.max} ${f.unit}.`)
        return [f.key, n]
      })) as SolarConditions
      const percent = shade ? Number(amount) : 0
      if (shade && (!amount.trim() || !Number.isFinite(percent) || percent < 0 || percent > 100)) throw new Error('L’atténuation doit être comprise entre 0 et 100 %.')
      const controller = new AbortController(); pending.current?.abort(); pending.current = controller; setBusy(true); setError(''); setResult(null)
      try { const v = await comparePanels(site, profile, weather, { shadedPanelId: shade ? shadeId : null, shadingPercent: percent, disconnectedPanelId: disconnect ? disconnectId : null }, controller.signal)
        if (!controller.signal.aborted) setResult(v)
      } catch (e) { if (!controller.signal.aborted) setError(message(e)) }
      finally { if (!controller.signal.aborted) setBusy(false) }
    } catch (e) { setError(message(e)) }
  }
  return <div className="solar-calculator">
    <section className="panel solar-calculator-panel"><div className="scenario-heading"><div><span className="solar-section-eyebrow">ATELIER ÉLECTRIQUE · 9 PANNEAUX</span><h2>Mesurer l’effet d’un ombrage ou d’une déconnexion</h2><p>2,79 kWc · trois chaînes de trois modules · même météo pour la référence et le scénario.</p></div><Badge tone="amber">Configuration pédagogique</Badge></div>
      <div className="solar-profile-notice"><ShieldAlert size={22} /><p><strong>Ce câblage est un exemple d’étude, distinct de PVDAQ.</strong> Chaque chaîne dispose d’un MPPT idéal indépendant. Déconnecter un panneau ouvre sa chaîne entière. Le calcul n’est pas validé sur une installation réelle.</p></div>
      {!profile && !error && <p role="status"><LoaderCircle size={18} /> Chargement du profil électrique…</p>}
      {profile && <form onSubmit={submit} className="solar-calculation-form"><fieldset disabled={busy} className="panel-workshop-fields"><legend>Paramètres du scénario</legend>
        <div className="panel-weather-grid">{fields.map(f => <label key={f.key} htmlFor={`panel-${f.key}`}>{f.label} <small>({f.unit})</small><input id={`panel-${f.key}`} type="number" step="any" min={f.min} max={f.max} required value={draft[f.key]} onChange={e => edit(() => setDraft({ ...draft, [f.key]: e.target.value }))} /></label>)}</div>
        <div className="panel-effects-grid"><section className="panel-effect-card"><label className="scenario-check"><input type="checkbox" checked={shade} onChange={e => edit(() => setShade(e.target.checked))} /><span><strong>Appliquer un ombrage</strong><small>Atténuation uniforme de la lumière reçue par tout le module.</small></span></label>
          <div className="panel-effect-controls"><label>Panneau ombragé<select aria-label="Panneau ombragé" disabled={!shade} value={shadeId} onChange={e => edit(() => setShadeId(e.target.value as PanelId))}>{panelIds.map(id => <option key={id}>{id}</option>)}</select></label>
            <label>Atténuation (%)<input aria-label="Atténuation (%)" type="number" min="0" max="100" step="1" required={shade} disabled={!shade} value={amount} onChange={e => edit(() => setAmount(e.target.value))} /></label></div>
          <p>0 % : aucun effet · 100 % : aucune irradiance sur ce module. Le pourcentage ne désigne pas une surface d’ombre.</p></section>
          <section className="panel-effect-card"><label className="scenario-check"><input type="checkbox" checked={disconnect} onChange={e => edit(() => setDisconnect(e.target.checked))} /><span><strong>Déconnecter un panneau</strong><small>Circuit ouvert : les trois panneaux de sa chaîne ne fournissent plus de courant.</small></span></label>
            <label>Panneau déconnecté<select aria-label="Panneau déconnecté" disabled={!disconnect} value={disconnectId} onChange={e => edit(() => setDisconnectId(e.target.value as PanelId))}>{panelIds.map(id => <option key={id}>{id}</option>)}</select></label>
            <p>Une diode de dérivation n’assure pas la continuité d’un câble débranché.</p></section></div>
      </fieldset><label className="solar-experimental-accept"><input type="checkbox" checked={accepted} required disabled={busy} onChange={e => setAccepted(e.target.checked)} /><span>J’utilise cet atelier pédagogique avec les hypothèses et limites affichées.</span></label>
        <div className="scenario-actions"><button type="submit" className="button button-primary" disabled={!accepted || busy}>{busy ? <LoaderCircle size={18} /> : <Calculator size={18} />}{busy ? 'Calcul en cours…' : 'Calculer l’effet sur la production'}</button><button className="text-button" type="button" disabled={busy} onClick={() => edit(() => { setShade(false); setDisconnect(false) })}>Rétablir tous les panneaux</button></div>
      </form>}
      {error && <div role="alert" className="solar-calculation-error"><p>{error}</p><button className="text-button" onClick={() => setAttempt(n => n + 1)}>Actualiser les paramètres</button><Link className="text-button" to="/connexion">Vérifier la connexion</Link></div>}
      {profile && <details className="solar-profile-details"><summary>Câblage, méthode et limites de l’atelier</summary><p>S1 : P1 → P2 → P3 · S2 : P4 → P5 → P6 · S3 : P7 → P8 → P9.</p><p>Modèle à une diode CEC par module ; même courant en série, une diode de dérivation équivalente de 0,5 V par module. Recherche du maximum de puissance sur les différentes branches de dérivation. Conversion AC par PVWatts, limite supposée de 3 kW.</p><ul>{profile.limitations.map(s => <li key={s}>{s}</li>)}</ul><p>Profil : {profile.profile_id} · empreinte {profile.profile_sha256.slice(0, 12)}.</p></details>}
    </section>
    <div ref={anchor} className="solar-results-anchor">{result && <section className="panel solar-results" aria-live="polite" aria-labelledby="panel-result-title"><div className="scenario-heading"><div><span className="solar-section-eyebrow">RÉSULTAT DU CIRCUIT CALCULÉ</span><h2 id="panel-result-title">Production normale et production simulée</h2><p>{format(result.scenario.inputs.poa_w_m2, 1)} W/m² · {format(result.scenario.inputs.ambient_temperature_c, 1)} °C · {format(result.scenario.inputs.wind_speed_m_s, 1)} m/s · neuf modules pédagogiques.</p></div><Badge tone="blue">Simulation calculée</Badge></div>
      <div className="solar-power-grid"><div><span>Référence saine · AC</span><strong data-testid="panel-reference">{format(result.reference.ac_power_kw)} <small>kW</small></strong><p>Neuf panneaux actifs, aucun ombrage.</p></div><div><span>Scénario · AC</span><strong data-testid="panel-scenario">{format(result.scenario.ac_power_kw)} <small>kW</small></strong><p>{result.scenario.effects.shaded_panel_id ? `${result.scenario.effects.shaded_panel_id} : atténuation ${result.scenario.effects.shading_percent} %` : 'Aucun ombrage'} · {result.scenario.effects.disconnected_panel_id ? `${result.scenario.effects.disconnected_panel_id} déconnecté` : 'Aucune déconnexion'}.</p></div><div className="solar-power-delta"><span>Écart scénario − référence</span><strong>{format(result.delta_ac_kw)} <small>kW</small></strong><p>{result.delta_ac_percent === null ? 'Référence nulle : pourcentage non défini.' : `${format(result.delta_ac_percent, 1)} % par rapport à la référence`}</p></div></div>
      <div className="solar-result-table-wrap"><table className="solar-result-table"><caption>Détail des chaînes · puissance DC avant conversion</caption><thead><tr><th>Chaîne / panneaux en série</th><th>Référence</th><th>Scénario</th><th>Courant</th><th>État calculé</th></tr></thead><tbody>{result.scenario.strings.map((s, i) => <tr key={s.string_id}><th>{s.string_id} · {s.panel_ids.join(' — ')}</th><td>{format(result.reference.strings[i].dc_power_kw)} kW</td><td>{format(s.dc_power_kw)} kW</td><td>{format(s.current_a, 2)} A</td><td>{s.status === 'OPEN_CIRCUIT' ? 'Circuit ouvert · chaîne arrêtée' : 'En fonctionnement'}</td></tr>)}</tbody></table></div>
      <div className="panel-state-grid">{result.scenario.panels.map(p => <div className={`panel-state ${p.string_open ? 'is-open' : p.bypassed ? 'is-bypassed' : ''}`} key={p.panel_id}><strong>{p.panel_id}<small>{p.string_id}</small></strong><span>{p.disconnected ? 'Déconnecté' : p.string_open ? 'Chaîne ouverte' : p.bypassed ? 'Diode conductrice' : 'Module actif'}</span><small>{format(p.effective_irradiance_w_m2, 1)} W/m² · {format(p.dc_contribution_kw * 1000, 1)} W DC</small></div>)}</div>
      <p className="solar-result-note">Une contribution négative sur un module dérivé représente la perte dans sa diode. Les kW AC incluent le rendement de conversion. Les points chauds, la tension minimale des onduleurs et les ombres sur des cellules ne sont pas modélisés.</p>
    </section>}</div>
  </div>
}

export function PanelWorkshop(props: Props) {
  const { installation, checking } = useInstallation()
  if (checking) return <p role="status">Vérification de l’installation…</p>
  if (!installation) return <section className="panel solar-calculator-panel"><h2>Connectez-vous pour accéder à l’atelier</h2><p>Sélectionnez votre installation autorisée pour ouvrir cet espace d’étude séparé des mesures.</p><Link className="button button-primary" to="/connexion">Se connecter</Link></section>
  return <Workshop key={installation.id} site={installation.id} {...props} />
}

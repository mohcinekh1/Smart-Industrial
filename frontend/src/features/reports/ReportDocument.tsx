import { formatDate, formatNumber } from '../../shared/format'
import type { SupervisionReport } from './supervision-report'

const channelNames = ['Puissance AC', 'Irradiance POA', 'Température ambiante']
const stamp = (value: string) => new Intl.DateTimeFormat('fr-FR', { timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) + ' UTC'

export function ReportDocument({ report }: { report: SupervisionReport }) {
  const { summary } = report
  return <article className="supervision-document" aria-label="Rapport de supervision solaire">
    <header className="report-masthead"><div><strong>SIIP</strong><span>Smart Industrial Intelligence Platform</span></div><span className="report-tag">PUBLIC · HISTORIQUE</span></header>
    <div className="report-title"><p className="report-eyebrow">Bilan de supervision photovoltaïque</p><h2>{report.installation.name}</h2>
      <p>{formatDate(report.firstDay)}{report.firstDay !== report.lastDay && ` — ${formatDate(report.lastDay)}`} · journées complètes en heure du site</p></div>
    <dl className="report-metadata"><div><dt>Périmètre électrique</dt><dd>Compteur AC de la centrale</dd></div><div><dt>Pas de mesure</dt><dd>15 minutes · {report.expectedSlots} créneaux attendus</dd></div>
      <div><dt>Fuseau d’affichage</dt><dd>America/Los_Angeles · UTC−7 sur cette période</dd></div><div><dt>Rapport préparé (horloge du navigateur)</dt><dd>{stamp(report.generatedAt)}</dd></div></dl>
    <section className="report-section"><h3>1. Bilan énergétique et météo</h3><div className="report-kpis">
      <div><span>Énergie estimée sur mesures valides</span><strong>{formatNumber(summary.observedEnergy)} <small>kWh</small></strong><p>{summary.powerCount}/{report.expectedSlots} créneaux de puissance</p></div>
      <div><span>Pic de puissance AC</span><strong>{formatNumber(summary.peakPower)} <small>kW</small></strong><p>Maximum observé sur la période</p></div>
      <div><span>Irradiance POA maximale</span><strong>{formatNumber(summary.peakIrradiance)} <small>W/m²</small></strong><p>Dans le plan des panneaux</p></div>
      <div><span>Température ambiante moyenne</span><strong>{formatNumber(summary.meanTemperature)} <small>°C</small></strong><p>Sur les mesures valides uniquement</p></div>
    </div><p className="report-callout">{summary.complete}/{report.expectedSlots} créneaux disposent des trois mesures valides ({formatNumber(summary.coverage)} %). Cette couverture décrit les données, pas la disponibilité technique de la centrale.</p></section>
    <section className="report-section"><h3>2. Détail par journée</h3><table className="report-table"><thead><tr><th>Date locale</th><th>Énergie estimée (kWh)</th><th>Pic AC (kW)</th><th>Puissance valide</th><th>3 mesures valides</th></tr></thead><tbody>
      {report.days.map(day => <tr key={day.day}><th scope="row">{formatDate(day.day)}</th><td>{formatNumber(day.observedEnergy)}</td><td>{formatNumber(day.peakPower)}</td><td>{day.powerCount}/96</td><td>{day.complete}/96</td></tr>)}
    </tbody></table></section>
    <section className="report-section"><h3>3. Qualité des mesures</h3><table className="report-table"><thead><tr><th>Grandeur</th><th>Valides</th><th>Absentes déclarées</th><th>Invalides</th><th>Non reçues</th></tr></thead><tbody>
      {report.quality.map((channel, index) => <tr key={channel.code}><th scope="row">{channelNames[index]}</th><td>{channel.valid}</td><td>{channel.missing}</td><td>{channel.invalid}</td><td>{channel.notReceived}</td></tr>)}
    </tbody></table><p className="report-caption">Comptages sur {report.expectedSlots} créneaux par grandeur. Une puissance égale à zéro reste valide ; une mesure absente ou invalide n’entre pas dans les calculs.</p></section>
    <section className="report-section report-method"><h3>4. Méthode et limites de lecture</h3><ul>
      <li>Énergie estimée = somme des puissances AC valides × 0,25 h. Une lacune n’est ni interpolée ni remplacée par zéro. Une journée incomplète conserve un bilan partiel, sans extrapolation à 24 h.</li>
      <li>La puissance AC conserve l’agrégation de la source (SOURCE_REPORTED). L’irradiance POA et la température sont des moyennes par intervalle. Ce calcul ne remplace pas un compteur d’énergie certifié.</li>
      <li>Les données sont des observations publiques rejouées, sans capteur physique connecté. Aucun rendement, performance ratio, état individuel de panneau ou panne n’est déduit de ce bilan.</li>
      <li>Ce rapport porte sur les mesures de supervision. Les diagnostics IA, leurs périodes distinctes et les interventions se consultent dans leurs rubriques dédiées.</li>
    </ul></section>
    <footer className="report-provenance"><h3>Source et traçabilité</h3><p>PVDAQ 2107 · NREL / OEDI · licence CC BY 4.0 · DOI 10.25984/1846021</p>
      <p>PUBLIC_DATASET · DATASET_REPLAY · horodatages source : {report.source.timestampTimeZone}</p>
      <dl><div><dt>Installation</dt><dd>{report.installation.id}</dd></div><div><dt>Source</dt><dd>{report.source.code} · configuration v{report.source.version}</dd></div><div><dt>Identifiant source</dt><dd>{report.source.id}</dd></div></dl>
      <p>Rapport de consultation v{report.schemaVersion} · lectures autorisées successives, non archivées comme un instantané transactionnel.</p>
    </footer>
  </article>
}

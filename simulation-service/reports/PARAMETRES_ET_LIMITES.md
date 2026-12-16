# Parametres et limites du candidat solaire

**16 decembre 2026 - preparation et calcul numerique uniquement.**

## Materiel documente et valeurs derivees

| Element | Valeur | Statut |
|---|---|---|
| Modules Hyundai HiS-M310TI | 2 880 | Quantites du JSON PVDAQ |
| Onduleurs ABB TRIO-27.6-TL-OUTD-S1B | 24 | JSON PVDAQ |
| Puissance DC declaree | 893 kW | JSON PVDAQ, valeur globale |
| Somme des modules x STC CEC | 892,8 kW | 2 880 x 310 W ; valeur candidate du moteur |
| Limite AC candidate | 662,4 kW | 24 x 27,6 kW nominals de la famille ; configuration du site non confirmee |
| Maximum de la famille produit | 720 kW au total | 24 x 30 kW, conditionnel ; ne constitue pas une limite de site confirmee |
| Technologie de cellule | PVDAQ mono-Si / CEC Multi-c-Si | Conflit non resolu ; reference de module a confirmer |

## Parametres du moteur

| Parametre | Valeur | Unite | Origine / statut |
|---|---:|---|---|
| `dc_nameplate_w` | 892800 | W DC | DERIVED_CANDIDATE |
| `ac_nameplate_w` | 662400 | W AC | OPERATING_LIMIT_ASSUMPTION |
| `gamma_pdc_per_c` | -0.00440233673 | 1/degC | CEC_CANDIDATE |
| `temp_ref_c` | 25 | degC cell | MODEL_CONVENTION |
| `noct_c` | 46.49 | degC cell | CEC_CANDIDATE |
| `module_efficiency` | 0.158274116865 | fraction | DERIVED_CEC_CANDIDATE |
| `transmittance_absorptance` | 0.9 | fraction | MODEL_DEFAULT_ASSUMPTION |
| `array_height_class` | 1 | class | MODEL_GEOMETRY_ASSUMPTION |
| `mount_standoff_inches` | 4 | inch | MODEL_CONVENTION |
| `dc_loss_fraction` | 0.14 | fraction | MODEL_DEFAULT_ASSUMPTION |
| `inverter_nominal_efficiency` | 0.96 | fraction | MODEL_DEFAULT_ASSUMPTION |
| `inverter_reference_efficiency` | 0.9637 | fraction | MODEL_CONVENTION |

Les valeurs par defaut sont des hypotheses de calcul documentees, jamais des mesures du site. Les valeurs CEC restent candidates a cause du conflit de technologie.

## Exemple effectivement calcule

Conditions de scenario choisies, sans reprise de mesures historiques. Vent explicite : 1 m/s dans les deux cas.

| Grandeur | Reference | Scenario |
|---|---:|---:|
| POA | 800 W/m2 | 600 W/m2 |
| Air | 25 degC | 35 degC |
| Temperature de cellule estimee | 52.154 degC | 55.365 degC |
| Puissance DC avant pertes | 628.860 kW | 464.072 kW |
| Puissance AC estimee | 520.197 kW | 384.143 kW |

Ecart scenario - reference : **-136.054 kW**, soit **-26.154 %**.

Ces nombres sont des sorties du moteur experimental pour les conditions choisies. Ils ne constituent ni des mesures PVDAQ, ni une erreur de prediction, ni une performance industrielle.

## Cinq controles principaux executes

1. Irradiance nulle : production nulle et unites en kW.
2. Reponse a la lumiere et a la temperature, hors ecretage.
3. Limite de puissance de conversion et bilan DC/AC.
4. Ecart A/B, reference nulle et repetition deterministe.
5. Refus des entrees invalides et des scenarios non pris en charge ; mode experimental obligatoire.

**Resultat reel : 5 tests executes, 0 echec, 0 erreur.** Aucune suite backend, frontend ou IA relancee.

## Non execute a cette etape

Comparaison de fidelite sur les donnees historiques, calage des pertes, validation de la limite AC du site, qualification du modele de module, ombrage partiel, deconnexion de panneau, integration HTTP et branchement de la page Simulation.

## Sources conservees

- Metadonnees PVDAQ : `ai-service/anomaly/data/raw/2107_system_metadata.json`, empreinte verifiee dans le profil.
- [Metadonnees publiques PVDAQ](https://oedi-data-lake.s3.amazonaws.com/pvdaq/2023-solar-data-prize/2107_OEDI/metadata/2107_system_metadata.json).
- [Catalogue officiel CEC/SAM](https://raw.githubusercontent.com/NatLabRockies/SAM/develop/deploy/libraries/CEC%20Modules.csv), ligne conservee avec empreinte dans `references/cec_his_m310ti.json`.
- [Fiche de la famille TRIO, page 8](https://www.fimer.com/sites/default/files/FIMER_TRIO-20.0_27.6-TL-OUTD-US_Quick%20Installation%20Guide_EN_RevB.pdf), pas de confirmation du reglage du site.
- Equations et valeurs par defaut pvlib 0.16.1 : liens dans le README et provenance parametre par parametre dans le profil.

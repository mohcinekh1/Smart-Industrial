# Contrat MQTT local — rejeu PVDAQ

Version de contrat : `1`. Ce contrat concerne une seule voie de recette, la puissance AC du site, sans représentant physique connecté.

Le topic autorisé est `siip/v1/installations/{installationId}/sensors/{sensorId}/measurements`. Les identifiants doivent correspondre au rattachement de l'installation, du capteur et de la source créés dans la base de recette. Le broker associe une identité producteur à ce seul topic par ACL ; la source est ensuite contrôlée à partir du contenu et de la configuration. Le client abonné ne reçoit pas une preuve cryptographique de l'identité du producteur dans le message.

Chaque message JSON contient `contract_version` (entier `1`), `message_id` (identifiant stable, non vide, au plus 256 octets UTF-8), `installation_id`, `sensor_id`, `source_id` et un tableau `points` contenant exactement un objet. Cet objet porte `external_signal: "ac_power_kw"`, `observed_at` avec fuseau UTC, `interval_end`, `value` numérique ou `null` et `source_unit: "kW"`. La valeur et les dates des essais sont prises dans le CSV vérifié ; le contrat ne crée aucune mesure. La fréquence de la source utilisée est de 15 minutes, et ne constitue pas une fréquence applicable à toute installation.

Transport imposé pour cette recette : QoS 1, publication non retenue, charge maximale de 65 536 octets. L'ACL limite la publication ; Mosquitto refuse les publications retenues. Un rejet d'enveloppe est audité par motif et empreinte SHA-256, sans copier son contenu ; un message admis passe par la procédure SQL existante, qui conserve le contenu original et traite les conflits. Un acquittement producteur/broker ne signifie pas stockage en base. L'acquittement de l'abonné intervient après la transaction SQL ; des doublons restent possibles et doivent être dédupliqués.

Cette interface est un contrat de **recette locale**, non un protocole de production. Pas de TLS ni de contrôle systématique de la valeur à la source ; les identités, droits, stockage durable amont, horloges et reprise doivent être qualifiés avant raccordement industriel.

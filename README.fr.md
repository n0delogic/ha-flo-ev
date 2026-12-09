# FLO EV Charging pour Home Assistant

[English version](README.md)

Intègre votre borne de recharge **FLO Home** dans Home Assistant : état en direct, recharges, énergie et coût,
ainsi que des boutons pour démarrer et arrêter la recharge.

> **Non officiel.** Ce projet n'est ni affilié à FLO, ni approuvé, ni pris en charge par FLO. Il utilise la même
> API cloud que l'application mobile FLO, que FLO peut modifier à tout moment. À utiliser à vos risques.

## Ce que vous obtenez

Un appareil par borne FLO Home de votre compte, avec :

| Entité | Détails |
| --- | --- |
| État | Disponible, voiture branchée, en charge, en pause (voiture ou borne), recharge terminée, en défaut, hors ligne... |
| Voiture branchée, En charge | Capteurs binaires, pratiques pour les automatisations |
| En ligne | Indique si la borne est connectée au réseau FLO |
| Énergie et coût de la dernière recharge | Avec le début, la fin et la durée en attributs |
| Énergie et coût sur 31 jours et sur 12 mois | Tels que calculés par FLO |
| Énergie rechargée (cumul) | Augmente à chaque recharge terminée ; à utiliser dans le **tableau Énergie** |
| Tarif, intensité maximale | Diagnostic |
| Démarrer la recharge, Arrêter la recharge | Boutons (bornes qui acceptent le démarrage et l'arrêt à distance) |

Les coûts utilisent le tarif enregistré dans votre compte FLO et la devise de votre installation Home Assistant.

L'état de la borne est lu toutes les minutes ; l'historique et les totaux toutes les 10 minutes et juste après
la fin d'une recharge.

## Bornes prises en charge

Les bornes FLO Home gérées dans l'app FLO sous *Ma borne* (X3, X5, X6, X8 avec un micrologiciel à jour).
Testée sur une **FLO Home X6** (micrologiciel 3.2.3). Les retours sur les autres modèles sont les bienvenus.

Les bornes publiques FLO ne sont pas prises en charge.

## Installation

### HACS (recommandé)

1. Dans HACS, ouvrez le menu (trois points) et choisissez **Dépôts personnalisés**.
2. Ajoutez `https://github.com/n0delogic/ha-flo-ev` avec la catégorie **Intégration**.
3. Installez **FLO EV Charging**, puis redémarrez Home Assistant.

### Manuelle

Copiez `custom_components/flo_ev` dans le dossier `custom_components` de votre configuration, puis redémarrez.

## Configuration

**Paramètres > Appareils et services > Ajouter une intégration > FLO EV Charging**, puis connectez-vous avec le
courriel et le mot de passe de l'app FLO. Si FLO n'accepte plus la connexion enregistrée, Home Assistant vous
redemande le mot de passe.

## Fonctionnement

La FLO Home X6 ne communique qu'avec le cloud FLO (OCPP) : il n'existe pas d'accès local. L'intégration se
connecte comme l'application (PingOne, code d'autorisation avec PKCE) et lit les adresses `v3.1/homestation` de
l'API de l'application. Votre mot de passe et le jeton de renouvellement restent dans la configuration de
Home Assistant ; ils ne sont envoyés qu'au service de connexion de FLO.

## Dépannage

* Téléchargez les diagnostics depuis la page de l'appareil (les données personnelles en sont retirées) et
  joignez-les à un ticket.
* Journaux détaillés : ajoutez `custom_components.flo_ev: debug` sous `logger:` dans `configuration.yaml`.

## Licence

MIT

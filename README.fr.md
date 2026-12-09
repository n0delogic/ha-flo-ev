<p align="center">
  <img src="custom_components/flo_ev/brand/icon@2x.png" alt="FLO EV Charging" width="128">
</p>

<h1 align="center">FLO EV Charging pour Home Assistant</h1>

<p align="center">
  Votre borne <b>FLO Home</b> dans Home Assistant : état en direct, recharges, énergie, coût,<br>
  et boutons pour démarrer ou arrêter la recharge.
</p>

<p align="center">
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge" alt="HACS Custom"></a>
  <img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fn0delogic%2Fha-flo-ev%2Fmain%2Fcustom_components%2Fflo_ev%2Fmanifest.json&query=%24.version&label=version&style=for-the-badge&color=30d158" alt="Version">
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.2%2B-18BCF2.svg?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2025.2+">
  <a href="https://github.com/n0delogic/ha-flo-ev/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/n0delogic/ha-flo-ev/validate.yml?branch=main&style=for-the-badge&label=checks" alt="Vérifications"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/n0delogic/ha-flo-ev?style=for-the-badge" alt="Licence"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=n0delogic&repository=ha-flo-ev&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Ouvrir dans HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=flo_ev"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Ajouter l'intégration"></a>
</p>

<p align="center"><a href="README.md">🇬🇧 English version</a></p>

> [!IMPORTANT]
> **Projet non officiel.** Il n'est ni affilié à FLO, ni approuvé, ni pris en charge par FLO. Il utilise la même API
> cloud que l'application mobile FLO, que FLO peut modifier à tout moment. À utiliser à vos risques.

---

## ✨ Fonctionnalités

- 🔌 **État en direct** de la borne : disponible, voiture branchée, en charge, en pause, recharge terminée, en défaut, hors ligne
- ⚡ **Démarrer et arrêter la recharge** depuis Home Assistant, un tableau de bord ou une automatisation
- 📈 **Recharge en direct** : puissance, intensité, tension et énergie de la recharge en cours
- 🔒 Interrupteur **Accès restreint**, le même réglage que dans l'application FLO
- 📊 **Dernière recharge** : énergie, coût, début, fin et durée
- 🗓️ **Totaux** sur 31 jours et sur 12 mois, en énergie et en coût, tels que calculés par FLO
- 🔋 Capteur d'**énergie cumulée** qui progresse pendant la recharge, prêt pour le **tableau Énergie**
- 💲 Les coûts utilisent **le tarif enregistré dans votre compte FLO** et la devise de votre Home Assistant
- 🔐 Une seule connexion avec le courriel et le mot de passe FLO ; Home Assistant ne les redemande que si FLO refuse la session
- 🏠 Un appareil par borne, plusieurs bornes par compte
- 🛠️ Un avis de réparation si le compte comprend aussi une ancienne borne que l'API de l'application ne sert pas
- 🌍 En français et en anglais

## 🚀 Installation

### Avec HACS (recommandé)

1. Cliquez sur le bouton **Ouvrir dans HACS** ci-dessus, ou dans HACS ouvrez le menu (⋮) > **Dépôts personnalisés** et
   ajoutez `https://github.com/n0delogic/ha-flo-ev` avec le type **Intégration**.
2. Téléchargez **FLO EV Charging**, puis redémarrez Home Assistant.
3. Cliquez sur **Ajouter l'intégration** ci-dessus, ou allez dans **Paramètres > Appareils et services > Ajouter une
   intégration > FLO EV Charging**.
4. Connectez-vous avec le courriel et le mot de passe de l'application FLO.

### Manuellement

Copiez `custom_components/flo_ev` dans le dossier `custom_components` de votre configuration, redémarrez
Home Assistant, puis ajoutez l'intégration comme ci-dessus.

## 📟 Entités

| Entité | Type | Remarques |
| --- | --- | --- |
| État | Capteur | `available`, `plugged_in`, `charging`, `suspended_ev`, `suspended_evse`, `finished`, `faulted`... (affichés en français) |
| Voiture branchée | Capteur binaire | Prise |
| En charge | Capteur binaire | Batterie en charge |
| Puissance, Intensité, Tension | Capteurs (kW, A, V) | En direct, pendant une recharge |
| Énergie de la recharge en cours | Capteur (kWh) | Attributs : `session_state`, `start`, `open` |
| En ligne | Capteur binaire | Connexion au réseau FLO (diagnostic) |
| Dernière recharge | Capteur (kWh) | Attributs : `start`, `end`, `duration_min`, `cost`, `rate` |
| Coût de la dernière recharge | Capteur | Dans votre devise |
| Énergie et coût sur 31 jours | Capteurs | Tels que calculés par FLO |
| Énergie et coût sur 12 mois | Capteurs | Tels que calculés par FLO |
| Énergie rechargée (cumul) | Capteur (kWh) | `total_increasing`, pour le tableau Énergie |
| Tarif | Capteur | Diagnostic |
| Intensité maximale | Capteur (A) | Diagnostic |
| Démarrer la recharge, Arrêter la recharge | Boutons | Bornes qui acceptent le démarrage et l'arrêt à distance |
| Accès restreint | Interrupteur | Activé, une recharge ne démarre qu'après validation (application FLO ou bouton Démarrer) |

L'état de la borne est relu toutes les minutes, toutes les 30 secondes pendant une recharge. L'historique et les totaux sont relus toutes les 10 minutes, ainsi
que juste après la fin d'une recharge ou l'appui sur un bouton.

## 🤖 Idées d'automatisations

**Être prévenu quand la recharge est terminée**

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.flo_home_x6_en_charge   # votre entité « En charge »
    from: "on"
    to: "off"
actions:
  - action: notify.mobile_app_mon_telephone
    data:
      message: >
        Recharge terminée : {{ states('sensor.flo_home_x6_derniere_recharge') }} kWh,
        {{ states('sensor.flo_home_x6_cout_de_la_derniere_recharge') }} $.
```

**Démarrer la recharge en heures creuses** (si la voiture ne le programme pas elle-même)

```yaml
triggers:
  - trigger: time
    at: "22:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.flo_home_x6_voiture_branchee
    state: "on"
actions:
  - action: button.press
    target:
      entity_id: button.flo_home_x6_demarrer_la_recharge
```

**Tableau Énergie :** ajoutez *Énergie rechargée (cumul)* dans *Appareils individuels*.

## ✅ Bornes prises en charge

Les bornes FLO Home visibles dans l'application FLO sous *Ma borne* (X3, X5, X6, X8 avec un micrologiciel à jour).

| Modèle | État |
| --- | --- |
| FLO Home X6 | Testée (micrologiciel 3.2.3) |
| FLO Home X3, X5, X8 | Devraient fonctionner, retours bienvenus |
| Bornes publiques FLO | Non prises en charge |

## 🔧 Fonctionnement

La FLO Home X6 ne communique qu'avec le cloud FLO (OCPP) et n'offre aucun accès local. L'intégration se connecte comme
l'application FLO (PingOne, code d'autorisation avec PKCE) et lit les adresses `v3.1/homestation` de l'API de
l'application. Votre mot de passe et le jeton de renouvellement restent dans la configuration de Home Assistant et ne
sont envoyés qu'au service de connexion de FLO.

## 🩺 Dépannage

- **Diagnostics :** sur la page de l'appareil, *Télécharger les diagnostics*. Les données personnelles (courriel,
  identifiants de borne, numéro de série) en sont retirées.
- **Journaux détaillés :** ajoutez ceci à `configuration.yaml`, redémarrez et joignez le journal à votre ticket :

  ```yaml
  logger:
    logs:
      custom_components.flo_ev: debug
  ```

- [Ouvrez un ticket](https://github.com/n0delogic/ha-flo-ev/issues) en indiquant le modèle et le micrologiciel de la borne.

## 🙏 Remerciements

Les données de recharge en direct, l'interrupteur d'accès restreint, la lecture de l'historique page par page et
plusieurs correctifs de connexion viennent de [jfchenier/ha-flo-ev](https://github.com/jfchenier/ha-flo-ev), de
Jean-Francois Chenier, sous licence MIT.

## 📄 Licence

[MIT](LICENSE)

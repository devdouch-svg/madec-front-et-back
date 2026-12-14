# Proposition — Déduction sur salaire (MyMadec)

**Objet :** ajouter un mode de paiement « Déduction sur salaire » pour les acheteurs employés.  
**Statut :** proposition MVP (à valider par le client).  
**Date :** octobre 2026

---

## 1. Besoin

Certains collaborateurs doivent pouvoir commander sans payer en espèces ni par carte au moment de l’achat. Le montant est **retenu sur la paie** en fin de mois, via la RH.

MyMadec **ne stocke pas les salaires**. Il cumule uniquement les montants à déduire et fournit un export pour la RH / la paie.

---

## 2. Périmètre MVP (proposé)

| Élément | Description |
|--------|-------------|
| Nouveau mode | `deduction_salaire` (en plus de espèces / carte / les deux) |
| Attribution | L’admin assigne ce mode à un acheteur |
| Commande mobile | L’acheteur placé en déduction commande ; le mode est enregistré sur la commande |
| Plafond | Réutilise le plafond mensuel existant (même règle de contrôle) |
| Suivi admin | Filtre « Déduction salaire » sur les commandes + export CSV/Excel/PDF |
| Rapport RH | API rapport mensuel : total par matricule / employé (montant à déduire) |

**Hors MVP (phases suivantes, optionnel) :** clôture de mois, validation RH dans l’app, intégration automatique logiciel de paie, règles avancées (plafond dédié, max/jour).

---

## 3. Circuit

```
Employé (mobile) → commande en déduction
       ↓
MyMadec (cumul des montants + plafond)
       ↓
Admin / Gestionnaire → export ou rapport mensuel
       ↓
RH / Paie → retenue sur salaire (hors MyMadec)
```

Montant retenu : **BL confirmé** s’il existe, sinon **montant dû** de la commande (hors annulées).

---

## 4. Rôles

| Acteur | Action |
|--------|--------|
| Admin | Active le mode sur les acheteurs, filtre, exporte, consulte le rapport |
| Gestionnaire | Consulte / exporte (selon droits actuels) |
| Acheteur | Commande si son compte est en `deduction_salaire` |
| RH | Reçoit le fichier ; applique la retenue dans son système |

---

## 5. Points à valider avec le client

1. Le montant final à déduire est-il bien celui du **BL** (quantités validées) ?  
2. Le **plafond mensuel** actuel suffit-il, ou faut-il un plafond dédié « déduction » ?  
3. Format d’export souhaité pour la RH (Excel colonnes : matricule, nom, total…) ?  
4. Faut-il pouvoir **combiner** déduction + espèces/carte sur le même compte (phase 2) ?  
5. Assabil / ETL doit-il connaître ce mode, ou reste-t-il interne MyMadec ?

---

## 6. Livrable technique (déjà préparé côté MyMadec)

- Mode `deduction_salaire` (users + commandes)
- Admin : attribution du mode, libellés, filtre commandes, export filtré
- `GET /api/v1/orders/deduction-salaire/report?year=YYYY&month=MM`

**Mobile :** afficher le mode si l’API `/payment-methods` renvoie `deduction_salaire` (évolution app à planifier).

---

## 7. Décision demandée

Merci de **valider ou amender** ce MVP afin de figer le cahier des charges et le planning de mise en production (y compris mise à jour de l’application mobile).

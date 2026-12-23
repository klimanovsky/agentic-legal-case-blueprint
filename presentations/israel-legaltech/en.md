---
marp: true
theme: case-blueprint
paginate: true
header: "LegalTech + AI Architecture — Israeli Boutique Law Firm (1–5 Lawyers)"
footer: "© 2026 Leonid Klimanovsky · AT/60/24 (Sept 18, 2026) · [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) · CC BY 4.0"
---

<!-- _class: lead -->

# LegalTech + AI Architecture
## Practical System Blueprint for Boutique Law Firms in Israel (1–5 Lawyers)

**Unifying Net HaMishpat (`נט המשפט`), Practice Management (`עודכנית` / `Techdin One`), Verified Legal Research (`נבו` / `טקדין`), and Closed AI via MCP**

> Moving from fragmented ad-hoc chats to a closed, auditable, and ethics-compliant legal workflow.

---

## 1. Four-Layer Israeli Boutique Architecture

```text
[1. Courts: Net HaMishpat (נט המשפט)]
  • Auto-sync of filings, court decisions, hearing dates & machine transcripts (תמליל מכונה)
          │
          ▼
[2. Practice Core (LPMS / DMS)]  ──► Odcanit Platinum 2.2 (עודכנית) or Techdin One
  • Case files, deadlines, time billing, document vault & strict user permissions
          │
          ├──► [3. Verified Legal Databases] ──► Nevo (נבו) / Techdin Legal (טקדין)
          │                                       • Verified statutes & 8M+ court decisions
          ▼  (Secured MCP Protocol / OAuth 2.0 + Lawyer-Level Access Control)
[4. Closed AI Workspace]  ──► Claude Team / ChatGPT Business / Microsoft Copilot
  • Standardized office Skills (repeatable workflows)
  • Mandatory lawyer verification of every source citation before court submission
```

---

## 2. Key Production Integrations (2026 Standard)

* **Courts -> Office Core (`נט המשפט`):**
  * **Odcanit** integration automatically pulls new court decisions, motions, and protocols into the exact case file and updates the office calendar.
  * Since January 2026, `נט המשפט` delivers automated hearing transcripts (**`תמליל מכונה`**)—audio plus synchronized PDF text ready for immediate indexing.
* **Office Base <-> AI via MCP:**
  * **Odcanit Platinum 2.2** provides an official **MCP connector** (`ai.od.co.il/mcp`, OAuth 2.0) linking cases, tasks, calendar, and billing directly to Claude, ChatGPT, Copilot, or Gemini—strictly enforcing each lawyer's existing permissions and audit logs.
  * Official setup video guide: [Connecting Odcanit to AI via MCP (YouTube)](https://www.youtube.com/watch?v=y06eQUpCRSA)
  * **Alternative Integrated Stack:** **Techdin One** + **Techdin Legal** (8M+ Israeli rulings, multi-thousand-page case analysis, contract review; ISO 27001 / 27017 / 27018 certified).
* **Grounded Legal Research (No Hallucinated Precedents):**
  * **Nevo MCP** (`stream.nevo.co.il/mcp/nevo`) connects directly to Claude for natural-language Hebrew legal research with clickable links back to the original ruling in Nevo.

---

## 3. Ethics & Compliance: Opinion `AT/60/24` (Updated Sept 18, 2026)

The Israel Bar Association National Ethics Committee updated Opinion **`את/60/24`**, establishing binding professional expectations (non-compliance creates a presumption of an ethical violation):

1. **Closed AI Contours Only for Client Data:** Uploading restricted client information (**`מידע מוגבל`**) to open consumer AI tools is prohibited without prior, explicit, and specific informed client consent (a generic engagement-letter clause is insufficient). Use business/enterprise tiers (**Team / Business / Enterprise**) with contractual zero-training guarantees.
2. **Zero Tolerance for Unverified Citations (Sec. 35):** No filing, factual claim, or legal precedent generated or surfaced by AI may be submitted to a court without personal verification against the primary source by the lawyer.
3. **No Autonomous Legal Agents (Sec. 52):** AI agents may not independently manage cases, advise clients, or submit filings; only bounded, logged, reversible technical actions under human oversight are permitted.

---

<!-- _class: compact -->

## 4. Recommended Stack for a Boutique Firm (1–5 Lawyers)

| Functional Layer | Primary Recommended Option | Alternative Option | Governance Controls |
| :--- | :--- | :--- | :--- |
| **Practice Management & Courts** | **Odcanit (`עודכנית`)** + `נט המשפט` module | **Techdin One** (unified practice + legal suite) | Role-based permissions, 2FA, centralized backup |
| **Verified Legal Research** | **Nevo (`נבו`)** + Nevo MCP connector | **Techdin Legal (`טקדין`)** | Mandatory click-through verification in primary DB |
| **Closed AI Workspace** | **Claude Team** or **ChatGPT Business** | **Microsoft 365 Copilot** (Word/Outlook native) | ZDR / no-training contract, zero consumer accounts |
| **Repeatable Office Workflows** | 3–5 standardized **Office Skills** (order summary, precedent research, contract checklist) | Shared verified prompt playbooks | Human-in-the-Loop sign-off before client/court use |

---

## 5. Practical 4-Step Rollout Roadmap

1. **Tool & Privacy Audit (Week 1):** Inventory every AI tool used in the office; classify each as *closed* (contractual ZDR / no training) or *open*, and ban open tools for restricted client records.
2. **Connect the Closed Contour (Week 2):** Provision a business AI tier (**Claude Team** / **ChatGPT Business**) and activate official MCP connectors for **Odcanit** (`ai.od.co.il/mcp`) and **Nevo** (`stream.nevo.co.il/mcp/nevo`).
3. **Standardize 3 Core Office Skills (Week 3):** Encode repeatable templates—*Judicial Order Summary*, *Hebrew Precedent Research Brief*, and *Contract Risk Review*—so every lawyer gets consistent, citation-backed output.
4. **Policy & Engagement Alignment (Week 4):** Adopt a concise internal verification protocol aligned with **`את/60/24`** (primary-source sign-off checklist) and update client engagement language where needed.

> **Source & License:** [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) · © 2026 Leonid Klimanovsky (`CC BY 4.0`). Informational architecture overview only—not formal legal or ethics advice.

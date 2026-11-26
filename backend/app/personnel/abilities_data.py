"""What each original agent can actually do: its task types, how a person starts each one, and what to expect.

Mapped from each agent's handle() code (2026-11-26) and kept honest by tests/test_ready.py, which checks that every task
type here is routed to that agent by the orchestrator.
* without_model: "works" | "partial" | "blocked" when no AI model is configured.
* run.kind: "none" (no input) | "product" | "supplier" | "keywords" | "amount" (SEK) | "link" (started elsewhere: run.href,
  explained by run.where).
Agents with no task types of their own (G-SUS and the persona specialists) are described by registry.participation().
"""
from __future__ import annotations

from typing import Any

ABILITIES: dict[str, list[dict[str, Any]]] = {'ceo': [{'task_type': 'ceo.evaluate_product',
          'label': 'Start product evaluation pipeline',
          'does': 'Queues five child tasks for one product with payload {product_id, rev}: risk.assess, '
                  'cfo.economics, product.score, opportunity.generate and flare.mutate.',
          'run': {'kind': 'product', 'required': True},
          'without_model': 'works',
          'needs_network': False,
          'side_effects': 'Creates 5 child Task rows. No approvals.'},
         {'task_type': 'ceo.evaluate_pipeline',
          'label': 'Evaluate discovered products',
          'does': "Selects products with status 'discovered' or 'investigating' and queues a ceo.evaluate_product "
                  'task for each, up to limit (default 25).',
          'run': {'kind': 'none'},
          'without_model': 'works',
          'needs_network': False,
          'side_effects': 'Creates up to `limit` child Task rows.'},
         {'task_type': 'ceo.weekly_review',
          'label': 'Weekly portfolio review',
          'does': 'Ranks scored products by opportunity_score. Among the top 10, a product with score>=65, '
                  "confidence>=0.6, status discovered/investigating/validated and compliance 'approved' gets a "
                  'product.launch approval request.',
          'run': {'kind': 'none'},
          'without_model': 'works',
          'needs_network': False,
          'side_effects': "Files LEVEL 4 'product.launch' Approval rows (an identical pending one is reused) and "
                          'writes approval.requested audit entries. It launches nothing.'}],
 'chief_intel': [{'task_type': 'intel.scan_market',
                  'label': 'Scan the market',
                  'does': "Takes keywords from the payload, or from the governance 'watchlist' state if none are "
                          'given.',
                  'run': {'kind': 'keywords', 'required': False},
                  'without_model': 'works',
                  'needs_network': False,
                  'side_effects': 'Creates child Task rows (research.collect per configured connector, plus '
                                  'trend.analyze). The handler itself makes no network call.'},
                 {'task_type': 'trend.analyze',
                  'label': 'Analyse trends',
                  'does': 'Groups stored TrendObservation rows by keyword (filtered to payload keywords if given) '
                          'into one series per platform:metric.',
                  'run': {'kind': 'none'},
                  'without_model': 'works',
                  'needs_network': False,
                  'side_effects': 'Writes Trend rows and updates Product.trend_velocity and '
                                  'Product.platforms_seen.'}],
 'cfo': [{'task_type': 'cfo.economics',
          'label': 'Unit economics and pricing',
          'does': 'Computes per-order unit economics (VAT, payment and marketplace fees, import duty for non-EU '
                  'suppliers, packaging, fulfilment, returns) and pricing scenarios.',
          'run': {'kind': 'product', 'required': True},
          'without_model': 'works',
          'needs_network': False,
          'side_effects': 'Writes Product.gross_margin and Product.net_margin.'},
         {'task_type': 'finance.capital_allocation',
          'label': 'Capital allocation recommendation',
          'does': 'Sums LedgerEntry revenue, costs and ad spend per product into contribution margin and ROAS, then '
                  'asks the rule-based finance engine for a split of available_sek with a 25% reserve, plus '
                  'discontinue candidates. It never moves money.',
          'run': {'kind': 'amount', 'required': False},
          'without_model': 'works',
          'needs_network': False,
          'side_effects': 'read-only'}],
 'risk': [{'task_type': 'risk.assess',
           'label': 'Compliance assessment',
           'does': "Runs the rule-based SE/EU compliance engine on the product's name, description, category and "
                   'tags, plus optional marketing copy, the affiliate flag and whether the supplier is outside the '
                   'EU.',
           'run': {'kind': 'product', 'required': True},
           'without_model': 'works',
           'needs_network': False,
           'side_effects': 'Writes Product.compliance_status and Product.compliance_report, and an audit entry '
                           "'compliance.assessed'."}],
 'research': [{'task_type': 'research.collect',
               'label': 'Collect platform signals',
               'does': "For each keyword, calls one platform connector's official API. Signals are stored as "
                       'TrendObservation rows and product candidates as new Product rows; a source_url already '
                       'stored is skipped.',
               'run': {'kind': 'link',
                       'href': '/personnel/chief_intel',
                       'where': "Started for each connected source by Eldrin's “Scan the market”."},
               'without_model': 'works',
               'needs_network': True,
               'side_effects': "Writes TrendObservation and Product rows. Blocked when the connector's env "
                               'credentials are missing (e.g.'}],
 'product_analyst': [{'task_type': 'product.score',
                      'label': 'Score opportunity',
                      'does': 'Computes the supplier reliability score (when the product has a supplier) and the '
                              'weighted opportunity score with confidence and breakdown, using the deterministic '
                              "scoring engine. It moves the product from 'discovered' to 'investigating'.",
                      'run': {'kind': 'product', 'required': True},
                      'without_model': 'works',
                      'needs_network': False,
                      'side_effects': 'Writes Product.opportunity_score, score_confidence, score_breakdown and '
                                      'status, and Supplier.reliability_score.'}],
 'transformation_lab': [{'task_type': 'opportunity.generate',
                         'label': 'Generate business transformations',
                         'does': 'Generates rule-based transformation ideas from the product name, category, tags '
                                 'and complaints, and business-model recommendations. It attaches the latest '
                                 'succeeded cfo.economics result for the product and stores an Opportunity.',
                         'run': {'kind': 'product', 'required': True},
                         'without_model': 'partial',
                         'needs_network': False,
                         'side_effects': 'Creates an Opportunity row. With enrich it also uses the LLM token budget '
                                         'and records a trace.'}],
 'supplier_intel': [{'task_type': 'supplier.evaluate',
                     'label': 'Supplier reliability',
                     'does': 'Computes a supplier reliability score and data coverage with the deterministic scoring '
                             'engine, and flags a score under 60.',
                     'run': {'kind': 'supplier', 'required': True, 'product': False},
                     'without_model': 'works',
                     'needs_network': False,
                     'side_effects': 'Writes Supplier.reliability_score.'},
                    {'task_type': 'supplier.inquiry_draft',
                     'label': 'Draft supplier inquiry',
                     'does': 'Builds an English wholesale-inquiry email from a fixed template (not an LLM). It asks '
                             'about samples, price tiers/MOQ, private label, CE and test reports, shipping to Sweden '
                             'and returns, and notes the GPSR/CE/REACH requirements.',
                     'run': {'kind': 'supplier', 'required': True, 'product': True},
                     'without_model': 'works',
                     'needs_network': False,
                     'side_effects': "Files a LEVEL 4 'supplier.send_inquiry' Approval row and audit entry. The "
                                     'draft is returned only in the task result.'}],
 'brand_studio': [{'task_type': 'brand.generate',
                   'label': 'Brand concepts',
                   'does': 'Asks the LLM for 3 brand concepts for a product (name, positioning, USP, voice, palette, '
                           'typography, slogans, personas, story, packaging), with trademark_check and domain_check '
                           "set to 'pending'.",
                   'run': {'kind': 'product', 'required': True},
                   'without_model': 'blocked',
                   'needs_network': False,
                   'side_effects': 'Uses the LLM budget and records a trace. Concepts are returned only in the task '
                                   'result; no BrandConcept rows are written.'}],
 'content': [{'task_type': 'content.generate',
              'label': 'Marketing content drafts',
              'does': 'Asks the LLM for one draft per creative angle (hook, body, CTA, claims to verify) for the '
                      'channel. It then runs the compliance engine over the generated copy and returns '
                      'claim/prohibited flags as risks.',
              'run': {'kind': 'product', 'required': True},
              'without_model': 'blocked',
              'needs_network': False,
              'side_effects': 'Uses the LLM budget and records a trace. Drafts are returned only in the task '
                              'result.'}],
 'advertising': [{'task_type': 'ads.plan',
                  'label': 'Paid ads plan',
                  'does': "Using the product's latest succeeded cfo.economics result, models an ad funnel per "
                          'platform (meta, tiktok, google_search, pinterest) from built-in CPM/CTR/CVR planning '
                          'assumptions or overrides.',
                  'run': {'kind': 'product', 'required': True},
                  'without_model': 'works',
                  'needs_network': False,
                  'side_effects': 'read-only'}],
 'store_builder': [{'task_type': 'store.draft_listing',
                    'label': 'Draft Shopify listing',
                    'does': 'For a product a human has compliance-approved, creates a DRAFT product in the connected '
                            'Shopify store through the Admin GraphQL API '
                            '(backend/app/integrations/connectors.py:180-189), then requests approval to publish it.',
                    'run': {'kind': 'product', 'required': True},
                    'without_model': 'works',
                    'needs_network': True,
                    'side_effects': 'External write: creates a DRAFT product in Shopify. Files a LEVEL 4 '
                                    "'store.publish_listing' Approval row and audit entry."}],
 'experiments': [{'task_type': 'experiment.evaluate',
                  'label': 'Evaluate experiment',
                  'does': "Compares the experiment's recorded actual results with its pre-registered success metrics "
                          '(experiments.decide) and computes the prediction error (MAPE).',
                  'run': {'kind': 'link',
                          'href': '/experiments',
                          'where': 'Starts by itself when you record results on an experiment in the Experiment '
                                   'Lab.'},
                  'without_model': 'works',
                  'needs_network': False,
                  'side_effects': 'Writes Experiment.decision, status, completed_at and lessons, and adds a Lesson '
                                  'row.'}],
 'self_improvement': [{'task_type': 'system.self_evaluate',
                       'label': 'Self-evaluation',
                       'does': 'Computes the mean forecast MAPE across completed and abandoned experiments, and '
                               'per-agent task counts, success and failure rates and cost.',
                       'run': {'kind': 'none'},
                       'without_model': 'works',
                       'needs_network': False,
                       'side_effects': 'read-only (proposals are returned only in the result and recommendations)'}],
 'perf_engineer': [{'task_type': 'perf.analyze',
                    'label': 'Performance analysis',
                    'does': 'Reads in-process telemetry: route p95 latency, SQL statements per request, L1 cache hit '
                            'rates, model load churn, context-over-budget events and external host error rates.',
                    'run': {'kind': 'none'},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Creates OptimizationProposal rows; existing fingerprints are skipped.'}],
 'creative_director': [{'task_type': 'creative.tournament',
                        'label': 'Creative tournament',
                        'does': 'Runs a Creative Tournament on a brief under a hard budget. Policy is checked first, '
                                'then an identical earlier result is reused from cache if one exists.',
                        'run': {'kind': 'link',
                                'href': '/creative',
                                'where': 'Write a brief in the Creative Center.'},
                        'without_model': 'blocked',
                        'needs_network': False,
                        'side_effects': 'Writes CreativeTournament and CreativeEntry rows, audit entries and an '
                                        'observability trace (committed inside the engine, so they persist even when '
                                        'the task ends blocked).'}],
 'model_hunter': [{'task_type': 'model.discover',
                   'label': 'Discover new models',
                   'does': "Searches the public Hugging Face Hub API for GGUF repositories matching the task's "
                           'search term, fetching details only for repositories that are new or changed.',
                   'run': {'kind': 'none'},
                   'without_model': 'works',
                   'needs_network': True,
                   'side_effects': "Upserts ModelCandidate rows and writes an audit entry 'models.discover' "
                                   '(committed). Blocked if DAEMON offline mode is on.'},
                  {'task_type': 'model.championship',
                   'label': 'Run model championship',
                   'does': 'Benchmarks every installed local chat model (or the listed keys) on the DAEMON benchmark '
                           'suite and the creative perf suite under deterministic decoding, within max_seconds.',
                   'run': {'kind': 'none'},
                   'without_model': 'blocked',
                   'needs_network': False,
                   'side_effects': 'Writes Championship, BenchmarkRun and ModelProfile rows and an audit entry '
                                   "'models.championship'."},
                  {'task_type': 'model.request_acquisition',
                   'label': 'Request model download',
                   'does': "For a shortlisted candidate, first runs a rules-only Devil's Advocate review of the "
                           "download. If the review does not block, it asks the policy engine for 'models.acquire', "
                           'which always requires approval, and files the approval request.',
                   'run': {'kind': 'link',
                           'href': '/autonomy',
                           'where': 'Use “Request download” on a shortlisted candidate in Model Hunter & Vault.'},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': 'Writes a Critique row, ModelCandidate status, critique_id and approval_id, an '
                                   'Approval row for models.acquire, and audit entries.'}],
 'devils_advocate': [{'task_type': 'decision.review',
                      'label': 'Review a decision',
                      'does': 'Reviews a decision record. It checks the 12-question protocol (objective, evidence, '
                              'alternatives, risks, verification, etc.), general rules, and a rule pack for the kind '
                              '(model_acquisition, account_request, plan, model_selection).',
                      'run': {'kind': 'link',
                              'href': '/autonomy#advocate',
                              'where': "Describe the decision under Model Hunter & Vault → Devil's Advocate."},
                      'without_model': 'works',
                      'needs_network': False,
                      'side_effects': "Writes a Critique row (status 'escalated' when blocking) and an audit entry "
                                      "'advocate.review'. It does not stop the reviewed action itself."}],
 'flare_engine': [{'task_type': 'flare.directions',
                   'label': 'Creative directions',
                   'does': 'Builds at least 5 genre-hybrid creative directions (G.creative_directions) and the top '
                           '10 genre matches from the product profile, learned Style DNA and genre usage.',
                   'run': {'kind': 'product', 'required': True},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': 'read-only'},
                  {'task_type': 'flare.mutate',
                   'label': 'Mutation engine',
                   'does': "Runs M.mutate over the product's name, category, tags, supplier and price, returns "
                           'mutation nodes and edges, flags mutations with regulatory risk of 4 or more, and saves '
                           "the result as graph 'mutation:<pid>'.",
                   'run': {'kind': 'product', 'required': True},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': "Replaces the GraphNode/GraphEdge rows of graph 'mutation:<pid>' (S.save_graph "
                                   'deletes then inserts, app/flare/service.py:132-138)'},
                  {'task_type': 'flare.sideways',
                   'label': 'Think Sideways',
                   'does': 'Runs sideways.think_sideways to find cross-industry domains, ideas and high-potential '
                           'items for a product.',
                   'run': {'kind': 'product', 'required': True},
                   'without_model': 'partial',
                   'needs_network': False,
                   'side_effects': "Replaces graph 'sideways:<pid>'. A fusion challenge inserts a CustomGenre "
                                   '(S.record_hybrid).'},
                  {'task_type': 'flare.field_analysis',
                   'label': 'Field analysis',
                   'does': 'Field Ops analysis of one product.',
                   'run': {'kind': 'product', 'required': True},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': 'read-only'},
                  {'task_type': 'flare.campaign_matrix',
                   'label': 'Campaign testing matrix',
                   'does': 'Checks the campaign.draft permission. Takes genres from the concept, or from the top '
                           'creative direction if there is no concept, and builds C.testing_matrix cells across '
                           'identity and platform with hook, message, CTA and measurement.',
                   'run': {'kind': 'product', 'required': True},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': 'Inserts draft Campaign rows. Launching one needs a LEVEL 5 approval through POST '
                                   '/api/flare/campaigns/{cid}/request-launch.'},
                  {'task_type': 'flare.assets',
                   'label': 'Generate brand assets',
                   'does': 'Checks the asset.generate permission. For one BrandConcept it generates each requested '
                           'kind (by default all visual and brief kinds) with the local procedural SVG provider or '
                           'text-brief templates.',
                   'run': {'kind': 'link',
                           'href': '/flare/brands',
                           'where': 'Open a concept in the Brand Laboratory.'},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': 'Inserts CreativeAsset rows (new version, parent_id and lineage_id set)'},
                  {'task_type': 'flare.revise',
                   'label': 'Revise concept',
                   'does': 'Checks the concept.revise permission. Applies a deterministic revision against the '
                           "concept's originality flags, repeats until it passes the anti-generic gate "
                           '(creative.revise_until_clean), and saves the result as a new version.',
                   'run': {'kind': 'link',
                           'href': '/flare/brands',
                           'where': 'Open a concept in the Brand Laboratory.'},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': 'Inserts a new BrandConcept version whose parent is the old one'},
                  {'task_type': 'flare.ecosystem',
                   'label': 'Build product ecosystem',
                   'does': 'Builds an ecosystem template (default edc_modular) against all products in the database, '
                           'showing modules, coverage and gaps. No UI button.',
                   'run': {'kind': 'none'},
                   'without_model': 'works',
                   'needs_network': False,
                   'side_effects': "Replaces graph 'ecosystem:<template>' (GraphNode/GraphEdge)"}],
 'flare_council': [{'task_type': 'flare.panel',
                    'label': 'Review panel',
                    'does': "Opens a 'panel' CollaborationSession over concept_ids. If only product_id is given, it "
                            'uses up to 3 draft or shortlisted concepts and creates any missing ones authored as '
                            'flare_engine.',
                    'run': {'kind': 'product', 'required': True},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Inserts a CollaborationSession. May insert up to 3 BrandConcepts.'},
                   {'task_type': 'flare.council',
                    'label': 'Creative council',
                    'does': "Opens a 'council' session for a product: either the given concepts or 3 ensured "
                            'concepts. It spawns persona.evaluate for the 8 DEFAULT_COUNCIL seats, or for the given '
                            'members, then synthesize.',
                    'run': {'kind': 'product', 'required': True},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Inserts a CollaborationSession and may insert BrandConcepts. Queues '
                                    'persona.evaluate and flare.synthesize tasks.'},
                   {'task_type': 'flare.competition',
                    'label': 'Creative competition',
                    'does': "Opens a 'competition' session. Each competitor (default DEFAULT_COMPETITORS) gets a "
                            'persona.concept task to author its own concept independently.',
                    'run': {'kind': 'product', 'required': True},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Inserts a CollaborationSession. Queues persona.concept tasks and a dependent '
                                    'flare.judge task.'},
                   {'task_type': 'flare.discussion',
                    'label': 'Structured discussion',
                    'does': "Opens a 'discussion' session with 7 fixed seats that run in a chain: scout, visionary, "
                            'architect, accountant, devils_advocate, creative_director, ceo.',
                    'run': {'kind': 'product', 'required': True},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Inserts a CollaborationSession and queues persona.turn tasks plus synthesize. '
                                    'The visionary seat inserts 3 BrandConcepts.'},
                   {'task_type': 'flare.judge',
                    'label': 'Judge competition',
                    'does': 'Normally spawned by flare.competition. It collects the concepts submitted in the '
                            "session, spawns persona.evaluate for each judge (seat 'judge:<id>'), and then "
                            'synthesize.',
                    'run': {'kind': 'link',
                            'href': '/flare/collab',
                            'where': 'Runs by itself at the end of a creative competition.'},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Updates session.concept_ids. Queues persona.evaluate and flare.synthesize '
                                    'tasks.'},
                   {'task_type': 'flare.synthesize',
                    'label': 'Conclude session',
                    'does': 'Concludes a session without forcing consensus. For a discussion it records the CEO '
                            'outcome, dissent and absent seats.',
                    'run': {'kind': 'link',
                            'href': '/flare/collab',
                            'where': 'Runs by itself at the end of a session.'},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'Updates CollaborationSession.decision, status and concluded_at, plus '
                                    "BrandConcept.panel_scores and status. Inserts a PersonaMemory 'win' for a "
                                    'competition.'}],
 'p_creative_analyst': [{'task_type': 'flare.campaign_analysis',
                         'label': 'Learn from campaign performance',
                         'does': 'Ranks campaigns by contribution after ad spend (C.analyse) and compares that with '
                                 'the engagement ranking.',
                         'run': {'kind': 'none'},
                         'without_model': 'works',
                         'needs_network': False,
                         'side_effects': "Deletes and inserts PersonaMemory 'calibration' rows"}],
 'p_audience_monetization': [{'task_type': 'flare.commercial.audience_monetization',
                              'label': 'Audience monetization ideas',
                              'does': 'Deterministic CM.analyse that returns hypotheses: a skills course, '
                                      'membership, disclosed affiliate guides, a sponsored newsletter and events, '
                                      'with legal notes. Uses the product or the payload name/text.',
                              'run': {'kind': 'product', 'required': False},
                              'without_model': 'works',
                              'needs_network': False,
                              'side_effects': 'read-only'}],
 'p_digital_assets': [{'task_type': 'flare.commercial.digital_assets',
                       'label': 'Digital asset ideas',
                       'does': 'Deterministic CM.analyse that returns: a printable checklist pack, a configurator '
                               'micro-SaaS, a template pack, a specialised database (only with verified data) and an '
                               'AI workflow.',
                       'run': {'kind': 'product', 'required': False},
                       'without_model': 'works',
                       'needs_network': False,
                       'side_effects': 'read-only'}],
 'p_b2b_opportunity': [{'task_type': 'flare.commercial.b2b_opportunity',
                        'label': 'B2B buyer matches',
                        'does': 'Deterministic regex match of the product text against 6 buyer groups: tradespeople, '
                                'municipalities/schools, sharing operators, hospitality, corporate gifting and '
                                "others. Returns 'Sell to <group>' opportunities with LOU/B2B legal notes.",
                        'run': {'kind': 'product', 'required': False},
                        'without_model': 'works',
                        'needs_network': False,
                        'side_effects': 'read-only'}],
 'p_licensing': [{'task_type': 'flare.commercial.licensing',
                  'label': 'Licensing check',
                  'does': "Without owns_ip it returns 'No licensable IP yet'. With owns_ip=true it returns design "
                          'licensing to regional retailers (with a register-at-EUIPO note) and educational-content '
                          'licensing.',
                  'run': {'kind': 'product', 'required': False},
                  'without_model': 'works',
                  'needs_network': False,
                  'side_effects': 'read-only'}],
 'p_local_opportunity': [{'task_type': 'flare.commercial.local_opportunity',
                          'label': 'Nordic market check',
                          'does': "Deterministic: returns 'Validate in Sweden first', with reasons from winter, "
                                  'outdoor or cycling keywords and Swedish VAT/consumer-information notes, plus a '
                                  "'Swedish-language content gap' item.",
                          'run': {'kind': 'product', 'required': False},
                          'without_model': 'works',
                          'needs_network': False,
                          'side_effects': 'read-only'}],
 'p_subscription_intel': [{'task_type': 'flare.commercial.subscription_intel',
                           'label': 'Subscription fit',
                           'does': 'Proposes a replenishment plan only when recurring_need finds a consumable, wear '
                                   "or expiry cycle; otherwise it returns 'No subscription recommended'. No UI "
                                   'button; it runs only through the /agents Dispatch form or POST /api/flare/run.',
                           'run': {'kind': 'product', 'required': False},
                           'without_model': 'works',
                           'needs_network': False,
                           'side_effects': 'read-only'}],
 'p_waste_to_value': [{'task_type': 'flare.commercial.waste_to_value',
                       'label': 'Waste-to-value ideas',
                       'does': 'Deterministic: returns off-cut and return-stock products, listing the materials '
                               'detected in the text, with permit and product-safety notes, plus a repair and '
                               'refurbish programme.',
                       'run': {'kind': 'product', 'required': False},
                       'without_model': 'works',
                       'needs_network': False,
                       'side_effects': 'read-only'}],
 'p_acquisition': [{'task_type': 'flare.commercial.acquisition',
                    'label': 'Screen acquisition candidates',
                    'does': "Without candidates it returns screening criteria only ('no deal-flow source "
                            "integrated'). For each candidate it computes asking/profit multiple and flags no "
                            'profit, a multiple above 4, or more than 70% of traffic from one channel.',
                    'run': {'kind': 'link',
                            'href': '/agents',
                            'where': 'Type the candidates in Agent Registry → Dispatch a task.'},
                    'without_model': 'works',
                    'needs_network': False,
                    'side_effects': 'read-only. required_approvals is stored only on the AgentMessage '
                                    '(app/agents/orchestrator.py:231-235); no Approval row is filed.'}]}

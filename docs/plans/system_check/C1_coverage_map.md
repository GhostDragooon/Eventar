# C1 coverage map

## Routes (from `app.openapi()` plus `/health`, `/whoami` — all 12 present in the openapi paths)

| route | checks |
|---|---|
| `GET /health` | C3b + C3d (no data needed) |
| `GET /whoami` | C3b + C3d (no data needed) |
| `POST /documents` | C2 + C3b + C3c + C3d + C4 |
| `POST /document_versions/{version_id}/approve` | C2 + C3b + C3c + C3d + C4 |
| `POST /documents/{version_id}/processing_jobs` | C2 + C3b + C3c + C3d + C4 |
| `GET /processing_jobs/{job_id}` | C2 + C3b + C3c + C3d + C4 |
| `POST /processing_jobs/{job_id}/retry` | C2 + C3b + C3c + C3d + C4 |
| `POST /processing_jobs/{job_id}/cancel` | C2 + C3b + C3c + C3d + C4 |
| `POST /retrieve` | C2 + C3b + C3c + C3d + C4 |
| `POST /events/{event_id}/application-snapshots` | C2 + C3b + C3c + C3d + C4 |
| `GET /application-snapshots/{snapshot_id}/docx` | C2 + C3b + C3c + C3d + C4 |
| `GET /application-snapshots/{snapshot_id}/drift` | C2 + C3b + C3c + C3d + C4 |

## Make targets, scripts, entry points

| entry | checks or reason |
|---|---|
| make e2e-hkcp (only Makefile target) | C2, C5a, C5d |
| python -m rag_api.forms.e2e | C2, C5a |
| python -m rag_api.forms.grid, rag_api.forms.placement | UNTESTED as CLIs: called by e2e (covered through it); no separate invocation |
| python -m rag_api.worker.ingest | C2, C3c, C4 |
| python -m rag_api.worker.embed | C2, C5a |
| python -m rag_api.worker.indexes, worker.login | C2 (login for tokens); indexes: UNTESTED, admin CLI for index assignment, covered by the migrations' seeded assignment |
| python -m rag_api.worker.forms | UNTESTED: form-map admin CLI, no journey step uses it |
| evaluation/runner.py, evaluation/forms/runner.py | C5a/C5f (tune/holdout harness is the untracked `live_check.py`/`harness2.py`, committed by F7); these two runners: UNTESTED, offline eval, not the running system |
| evaluation/tools/{build_manifest,check_quotes,ingest_corpus,load_cases}.py | C5a (ingest_corpus, load_cases used to build the fixture); build_manifest, check_quotes: UNTESTED, offline corpus tools |
| scripts/rag/query.sh | C2 (one retrieve through curl wrapper) |
| scripts/ci/replay-and-verify.sh | UNTESTED: uses `supabase db reset` against the `Eventar` container name `supabase_db_Eventar`; the clean room is `cleanroom`. C3a runs its own `db reset`; chain verifiers are CPD platform |
| scripts/check-handoff.mjs | ran in pre-commit on every commit of this check |
| scripts/validate_claim.py | UNTESTED: not part of RAG system |
| scripts/check-ui-{colours,primitives,sizes,units}.mjs, ui-units-baseline.json | UNTESTED: UI, out of scope |
| scripts/demo/*, scripts/backtest/*, scripts/cpd/reconcile-event.ts, scripts/stress/dispatch-stress.ts, scripts/db/schema-summary.mjs | UNTESTED: CPD app scripts (TypeScript, need pnpm/Next), out of RAG scope |

## Database functions (`public`, `app_private`; pg_proc join pg_namespace)

| function | kind | checks or reason |
|---|---|---|
| `app_private.agenda_block_inside_event_window` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.agenda_blocks_draft_only_writes` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.audit_body_rule_content` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.audit_event_save` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.audit_evidence_delete` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.auth_email` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.block_has_survey_answers` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.body_rule_content_hash` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.can_run_door` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.can_write_event` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.can_write_hero_object` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.current_staff_id` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.current_staff_org_id` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.enforce_event_writer` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.event_of_row` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.events_draft_only_detail_edits` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.is_eventar_staff` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.is_org_admin` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.is_org_member` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.occurrence_event_guard` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.occurrence_window_check` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.registrations_capacity_guard` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.require_active_staff` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.resolve_actor` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.speaker_checkin_inside_window` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.staff_for_subject` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.text_list_ok` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.text_ok` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `app_private.write_submission_details` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.accept_invite_token` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.add_event_accreditation_group` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.add_event_accreditation_row` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.add_event_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.award_attendance_credit` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.build_profile_snapshot` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.bulk_update_event_status` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.check_accreditation_tie` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.claim_registrations_for_user` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.compute_accreditation_credit` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.compute_audit_hash` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.compute_credit_ledger_hash` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.compute_evidence_hash` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.confirm_credit_entry` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.create_default_event_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.create_event_application_snapshot` | definer | C2 (snapshot) + C3a |
| `public.create_event_with_blocks` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.create_invite_token` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.declare_licence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.event_registration_eligibility` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.freeze_accreditation_groups_if_credited` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.freeze_accreditation_occurrences_if_credited` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.freeze_accreditations_if_credited` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.freeze_cpd_config_if_credited` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.freeze_occurrence_window_if_credited` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.get_org_participants` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.grant_consent` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.handle_new_user` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.lapse_licence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.link_accreditation_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.lowercase_email` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.mark_attended` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.professional_profiles_touch_discovery_opt_in_at` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.pseudonymise_user` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.publish_event` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.rag_add_form_field_citation` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_advance_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_approve_form_map` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_assign_retrieval_index` | definer | C2 (retrieve) |
| `public.rag_can_read_document` | definer | C2 (approve, retrieve) + C3b |
| `public.rag_can_read_version` | definer | C2 (approve, retrieve) + C3b |
| `public.rag_citation_eligible` | definer | C2 (approve, retrieve) + C3b |
| `public.rag_claim_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_close_retrieval_index_assignment` | definer | C2 (retrieve) |
| `public.rag_complete_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_create_embedding_index` | definer | C2 (retrieve) |
| `public.rag_create_form_template` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_enqueue_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_fail_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_finish_cancelled_job` | definer | C3c (job transitions) + C4 |
| `public.rag_form_chain` | invoker | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_heartbeat_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_lexical_search` | invoker | C2 (retrieve) |
| `public.rag_link_form_revision` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_record_document_approval` | definer | C2 (approve, retrieve) + C3b |
| `public.rag_record_retrieval_trace` | definer | C2 (retrieve) |
| `public.rag_request_job_cancel` | definer | C3c (job transitions) + C4 |
| `public.rag_requeue_expired_jobs` | definer | C3c (job transitions) + C4 |
| `public.rag_resolve_embedding_index` | definer | C2 (retrieve) |
| `public.rag_retire_form_map` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_retry_processing_job` | definer | C3c (job transitions) + C4 |
| `public.rag_review_form_item` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_set_embedding_index_status` | definer | C2 (retrieve) |
| `public.rag_unlink_form_revision` | definer | UNTESTED — form-map admin function; callers: worker/forms.py CLI only (grep), none in an API route or the e2e path |
| `public.rag_vector_search_0b6e0001` | invoker | C2 (retrieve) + C3a (execute grants) |
| `public.rag_vector_search_0b6e0002` | invoker | C2 (retrieve) + C3a (execute grants) |
| `public.rag_vector_search_0b6e0003` | invoker | C2 (retrieve) + C3a (execute grants) |
| `public.rag_vector_search_0b6e0004` | invoker | C2 (retrieve) + C3a (execute grants) |
| `public.rag_vector_search_0b6e0005` | invoker | C2 (retrieve) + C3a (execute grants) |
| `public.rag_vector_search_0b6e00f0` | invoker | C2 (retrieve) + C3a (execute grants) |
| `public.rag_version_withdrawn` | invoker | C2 (approve, retrieve) + C3b |
| `public.rate_limit_backoff` | definer | UNTESTED — no caller in rag_api (grep); CPD app function |
| `public.rate_limit_check` | definer | UNTESTED — no caller in rag_api (grep); CPD app function |
| `public.reconcile_group_credit` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.record_credit_entry` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.record_participation_evidence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.record_session_revocation` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.registration_credit_status` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.registrations_guest_insert_no_user_id` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.registrations_link_columns_immutable_from_client` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.remove_event_accreditation_group` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.remove_event_accreditation_row` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.remove_event_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.remove_registration_role` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.revoke_licence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.self_check_in` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.set_event_cpd_config` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.set_event_organisation` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.set_event_submission_details` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.set_primary_licence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.set_registration_role` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.set_staff_role` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.supersede_licence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.sync_default_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.sync_registration_checkin_summary` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.touch_updated_at` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.transition_dsr` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.trigger_reconcile_on_attendance_points_change` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.unlink_accreditation_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.update_event_occurrence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.update_event_with_blocks` | invoker | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.update_registration_contact` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.verify_audit_chain` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.verify_evidence_chain` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.verify_ledger_chain` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.verify_licence` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.withdraw_consent` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |
| `public.write_audit_event` | definer | UNTESTED — out of RAG scope (CPD/event platform); not exercised by this check, owned by `pnpm test:rls` (not run here) |

Totals: 137 functions, 29 mapped to a check, 108 untested with a written reason, 0 unmapped.

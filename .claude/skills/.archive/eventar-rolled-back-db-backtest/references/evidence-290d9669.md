audit rows before/after: 160105 160106
accrediting_bodies_rule_content_audit|CREATE TRIGGER accrediting_bodies_rule_content_audit AFTER INSERT OR UPDATE OF category_taxonomy, cycle_config ON public.accrediting_bodies FOR EACH ROW EXECUTE FUNCTION app_private.audit_body_rule_content()
my probe left one permanent local audit row from an unexpected body-insert trigger
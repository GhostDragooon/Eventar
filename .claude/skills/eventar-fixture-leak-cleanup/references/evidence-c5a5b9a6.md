-    async function cleanupA2({ eventId, reg }: { bodyId: string; eventId: string; user: TestUser; reg: { id: string; code: string } }) {
+    async function cleanupA2({ bodyId, eventId, user, reg }: { bodyId: string; eventId: string; user: TestUser; reg: { id: string; code: string } }) {
+      await mustDelete(admin.from('practitioner_licences').delete().eq('body_id', bodyId), 'A2 licence fixture');
+      await mustDelete(admin.from('accrediting_bodies').delete().eq('id', bodyId), 'A2 body fixture');
+      await deleteTestUser(user);
-    if (staffEmails.length) await admin.from('staff').delete().in('email', staffEmails);
-    if (bodyIds.length) await admin.from('accrediting_bodies').delete().in('id', bodyIds);
-    if (orgIds.length) await admin.from('organisations').delete().in('id', orgIds);
+    if (staffEmails.length) await mustDelete(admin.from('staff').delete().in('email', staffEmails), 'B9S1A staff');
+    if (bodyIds.length) await mustDelete(admin.from('accrediting_bodies').delete().in('id', bodyIds), 'B9S1A bodies');
+    if (orgIds.length) await mustDelete(admin.from('organisations').delete().in('id', orgIds), 'B9S1A orgs');
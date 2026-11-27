-- Snapshot das rotinas do wger em coach.routine_snapshot, antes de uma escrita
-- da implantação (regra do projeto: antes de qualquer escrita no wger, o
-- snapshot; o wger não desfaz).
--
-- Não roda sozinho: os scripts de deploy/wger/ o enviam ao psql dentro da
-- transação da escrita, logo depois do BEGIN e antes do SQL que escreve. Se a
-- gravação falhar (schema coach ausente, tabela travada além do lock_timeout,
-- banco fora), o ON_ERROR_STOP encerra o psql, a transação não fecha e nada é
-- escrito no wger.
--
-- Variável psql: :'snapshot_reason' (o motivo gravado em cada linha).
--
-- Uma linha por rotina, com a cópia JSON das linhas dela (rotina, dias, slots,
-- entradas e configurações de progressão). Sem rotina no banco, grava uma linha
-- sem rotina, para a escrita ficar registrada. Imprime no stderr quantas linhas
-- gravou.

WITH saved AS (
    INSERT INTO coach.routine_snapshot (id, created_at, reason, wger_routine_id, content)
    SELECT gen_random_uuid(), now(), :'snapshot_reason', r.id, jsonb_build_object(
        'source', 'deploy/wger/routine-snapshot.sql',
        'routine', to_jsonb(r),
        'days', COALESCE((
            SELECT jsonb_agg(to_jsonb(d) || jsonb_build_object('slots', COALESCE((
                SELECT jsonb_agg(to_jsonb(s) || jsonb_build_object('entries', COALESCE((
                    SELECT jsonb_agg(to_jsonb(e) || jsonb_build_object('configs', jsonb_build_object(
                        'weight', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                   FROM manager_weightconfig c WHERE c.slot_entry_id = e.id),
                        'max_weight', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                       FROM manager_maxweightconfig c WHERE c.slot_entry_id = e.id),
                        'repetitions', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                        FROM manager_repetitionsconfig c WHERE c.slot_entry_id = e.id),
                        'max_repetitions', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                            FROM manager_maxrepetitionsconfig c WHERE c.slot_entry_id = e.id),
                        'rir', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                FROM manager_rirconfig c WHERE c.slot_entry_id = e.id),
                        'max_rir', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                    FROM manager_maxrirconfig c WHERE c.slot_entry_id = e.id),
                        'rest', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                 FROM manager_restconfig c WHERE c.slot_entry_id = e.id),
                        'max_rest', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                     FROM manager_maxrestconfig c WHERE c.slot_entry_id = e.id),
                        'sets', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                 FROM manager_setsconfig c WHERE c.slot_entry_id = e.id),
                        'max_sets', (SELECT COALESCE(jsonb_agg(to_jsonb(c) ORDER BY c.id), '[]')
                                     FROM manager_maxsetsconfig c WHERE c.slot_entry_id = e.id)
                    )) ORDER BY e.id)
                    FROM manager_slotentry e WHERE e.slot_id = s.id), '[]'::jsonb)) ORDER BY s.id)
                FROM manager_slot s WHERE s.day_id = d.id), '[]'::jsonb)) ORDER BY d.id)
            FROM manager_day d WHERE d.routine_id = r.id), '[]'::jsonb)
    )
    FROM manager_routine r
    UNION ALL
    SELECT gen_random_uuid(), now(), :'snapshot_reason', NULL, '{}'::jsonb
    WHERE NOT EXISTS (SELECT 1 FROM manager_routine)
    RETURNING 1
)
SELECT count(*) AS snapshot_count FROM saved \gset
\warn 'snapshot gravado em coach.routine_snapshot:' :snapshot_count 'linha(s)'

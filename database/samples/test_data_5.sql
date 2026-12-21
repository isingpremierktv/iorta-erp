USE iorta;
INSERT INTO ast_category(name,asset_class,useful_life_months) VALUES ('Aircon','equipment',60);
SET @a1=UUID(), @a2=UUID(), @jo=UUID();
INSERT INTO ast_asset(id,asset_tag,category_id,name,brand,branch_id,room_id,purchase_date,purchase_cost,created_by) VALUES (@a1,'A-000001',1,'Room 1 aircon 2HP','Carrier',1,1,'2021-03-01',38000,1);
INSERT INTO jo_job_order(id,jo_no,branch_id,work_category,asset_id,room_id,title,priority,room_out_of_service,reported_by,reported_at)
 VALUES (@jo,'JO-000001',1,'aircon',@a1,1,'Aircon not cooling','P1',1,1,'2026-12-22 19:00');
UPDATE jo_job_order SET status='acknowledged',acknowledged_by=2,acknowledged_at='2026-12-22 19:20' WHERE id=@jo;
UPDATE jo_job_order SET status='in_progress',started_at='2026-12-22 20:00' WHERE id=@jo;
-- compressor dead: replace the unit
INSERT INTO ast_asset(id,asset_tag,category_id,name,brand,branch_id,room_id,purchase_date,purchase_cost,created_by) VALUES (@a2,'A-000002',1,'Room 1 aircon 2HP inverter','Daikin',1,1,'2026-12-23',45000,1);
UPDATE ast_asset SET status='replaced',replaced_by_asset_id=@a2 WHERE id=@a1;
UPDATE jo_job_order SET status='replaced',outcome='replaced',failure_cause='wear_and_tear',replacement_asset_id=@a2,completed_at='2026-12-23 15:00',contractor_cost=2500 WHERE id=@jo;
UPDATE jo_job_order SET status='done',confirmed_by=1,confirmed_at='2026-12-23 16:00' WHERE id=@jo;
INSERT INTO ast_asset_event(id,asset_id,event_type,event_date,job_order_id,cost,note) VALUES (UUID(),@a1,'replaced','2026-12-23 15:00',@jo,2500,'Compressor failed');
SELECT jo_no,status,outcome,response_minutes,downtime_minutes,total_cost FROM jo_job_order;
SELECT asset_tag,brand,status FROM ast_asset ORDER BY asset_tag;

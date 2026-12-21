USE iorta;
INSERT INTO org_company(name) VALUES ('i-Sing KTV');
INSERT INTO org_branch(company_id,code,name) VALUES (1,'B01','Sample Branch');
INSERT INTO room_type(name,max_capacity) VALUES ('Medium',10);
INSERT INTO room(branch_id,room_type_id,code,name) VALUES (1,1,'R01','Room 1');
INSERT INTO rate_plan(name,effective_from) VALUES ('Standard 2027','2027-01-01');
INSERT INTO rate_rule(rate_plan_id,name,band_start,band_end,room_type_id,block_minutes,price_per_block,consumable_per_hour) VALUES (1,'Day promo','09:00','17:00',1,60,300,NULL),(1,'Night','17:00','03:00',1,60,500,500);
INSERT INTO cat_uom(code,name) VALUES ('kg','Kilogram'),('pc','Piece');
INSERT INTO cat_category(name,kind) VALUES ('Meat','raw_material');
INSERT INTO cat_item(sku,name,category_id,item_type,stock_uom_id) VALUES ('RM-0001','Pork belly',1,'purchased',1);
INSERT INTO inv_location(branch_id,name,location_type) VALUES (1,'Kitchen','kitchen');
INSERT INTO inv_stock_move(id,branch_id,location_id,item_id,moved_at,business_date,move_type,qty,unit_cost)
 VALUES (UUID(),1,1,1,NOW(),CURDATE(),'opening',2.5,320.00);
SELECT name,band_start,band_end,hour_count_mode FROM rate_rule;
SELECT qty,unit_cost,total_cost FROM inv_stock_move;

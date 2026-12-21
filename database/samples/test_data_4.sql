USE iorta;
INSERT INTO cat_category(name,kind) VALUES ('Food','food');
INSERT INTO cat_item(sku,name,category_id,item_type,stock_uom_id) VALUES ('MN-0001','Sisig',2,'menu',2);
SET @o=(SELECT id FROM pos_order LIMIT 1), @l1=UUID(), @l2=UUID(), @w=UUID();
INSERT INTO pos_order_line(id,order_id,line_no,item_id,qty,unit_price,line_total,vat_type,ordered_at,status) VALUES (@l1,@o,1,2,1,350,350,'vatable',NOW(),'served');
-- guest returns spoiled sisig; kitchen remakes it at no charge
INSERT INTO pos_order_line(id,order_id,line_no,item_id,qty,unit_price,line_total,vat_type,ordered_at,notes) VALUES (@l2,@o,2,2,1,0,0,'vatable',NOW(),'Remake of line 1');
UPDATE pos_order_line SET status='returned' WHERE id=@l1;
INSERT INTO inv_waste(id,branch_id,location_id,item_id,qty,reason,recorded_by,recorded_at,business_date) VALUES (@w,1,1,2,1,'returned_by_guest',1,NOW(),CURDATE());
INSERT INTO pos_order_return(id,branch_id,business_date,order_id,order_line_id,qty,reason,fault,resolution,replacement_line_id,waste_id,reported_by,reported_at,approved_by)
 VALUES (UUID(),1,CURDATE(),@o,@l1,1,'spoiled','kitchen','remake',@l2,@w,1,NOW(),2);
SELECT r.reason,r.fault,r.resolution,l.status FROM pos_order_return r JOIN pos_order_line l ON l.id=r.order_line_id;

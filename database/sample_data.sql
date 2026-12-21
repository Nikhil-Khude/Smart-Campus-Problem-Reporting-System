USE smart_campus_db;

-- Insert default problem categories

INSERT INTO CATEGORY
(category_name, Subcatagory_Name, Resolution_SLA_Hours)
VALUES
('Electrical', NULL, 24),
('Plumbing', NULL, 24),
('Cleanliness', NULL, 12),
('Infrastructure', NULL, 48),
('Water Supply', NULL, 12),
('Other', NULL, 48);

-- Verify categories

SELECT * FROM CATEGORY;
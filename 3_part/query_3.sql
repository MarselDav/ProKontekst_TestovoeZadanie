SELECT DISTINCT
	productsID,
	productsPrice,
	CASE 
		WHEN productsPrice <= 4000 THEN 'дешёвый'
		WHEN productsPrice > 4000 AND productsPrice <= 7000 THEN 'нормальный'
		WHEN productsPrice > 7000 THEN 'премиальный'
	END AS category
FROM products;
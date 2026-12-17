CREATE TABLE products (
	productsPurchaseID BIGINT,
	productsID BIGINT,
	productsPrice DOUBLE PRECISION
);

CREATE TABLE purchases (
	lastsignTrafficSource TEXT,
	purchaseID BIGINT,
	purchaseRevenue DOUBLE PRECISION,
	purchaseDateTime TIMESTAMP
);
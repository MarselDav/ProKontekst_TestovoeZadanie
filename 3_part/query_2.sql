SELECT DISTINCT ON (DATE_TRUNC('day', purchaseDateTime))
    DATE_TRUNC('day', purchaseDateTime) AS purchase_date,
    productsID,
    MAX(productsPrice) AS products_price
FROM purchases pu
JOIN products pr
    ON pu.purchaseID = pr.productsPurchaseID
GROUP BY DATE_TRUNC('day', purchaseDateTime), productsID
ORDER BY DATE_TRUNC('day', purchaseDateTime) ASC,
         COUNT(*) DESC,
         productsID ASC;
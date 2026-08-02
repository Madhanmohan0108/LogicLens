CREATE TABLE users (id INTEGER, name TEXT);
CREATE TABLE orders (id INTEGER, user_id INTEGER, amount INTEGER);
INSERT INTO users VALUES (1, 'Madhan'), (2, 'Riya');
INSERT INTO orders VALUES (1, 1, 500), (2, 3, 300);
SELECT users.name, orders.amount FROM users JOIN orders ON users.id = orders.user_id;
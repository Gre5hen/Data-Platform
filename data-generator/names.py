"""Deterministic, human-readable synthetic names for warehouse dimensions."""

CATEGORY_PRODUCTS = {
    'Смартфоны': (['Samsung', 'Xiaomi', 'Realme', 'Honor', 'Motorola'], ['Galaxy', 'Redmi', 'Note', 'Edge', 'Lite'], ['128 ГБ', '256 ГБ', '5G', 'Dual SIM']),
    'Ноутбуки': (['Lenovo', 'ASUS', 'Acer', 'HP', 'MSI'], ['IdeaPad', 'VivoBook', 'Aspire', 'Pavilion', 'Modern'], ['14 дюймов', '15.6 дюйма', '16 ГБ RAM', '512 ГБ SSD']),
    'Мониторы': (['LG', 'Samsung', 'AOC', 'Philips', 'BenQ'], ['Office', 'Ultra', 'View', 'Pro', 'Gaming'], ['24 дюйма', '27 дюймов', 'IPS', '144 Гц']),
    'Компьютерная периферия': (['Logitech', 'Razer', 'A4Tech', 'Defender', 'HyperX'], ['Мышь', 'Клавиатура', 'Гарнитура', 'Веб-камера', 'Коврик'], ['беспроводная', 'игровая', 'USB', 'компактная']),
    'Телевизоры': (['Samsung', 'LG', 'TCL', 'Hisense', 'Haier'], ['Smart TV', 'QLED', 'LED', 'Ultra HD', 'Cinema'], ['43 дюйма', '50 дюймов', '55 дюймов', '65 дюймов']),
    'Кухонная техника': (['Bosch', 'Philips', 'Tefal', 'Redmond', 'Kitfort'], ['Блендер', 'Кофеварка', 'Миксер', 'Чайник', 'Мультиварка'], ['1200 Вт', '1.5 л', 'серебристый', 'чёрный']),
    'Бытовая техника': (['Bosch', 'Haier', 'Beko', 'LG', 'Indesit'], ['Пылесос', 'Стиральная машина', 'Холодильник', 'Утюг', 'Сушильная машина'], ['экономичный', 'белый', 'инверторный', 'компактный']),
    'Инструменты': (['Bosch', 'Makita', 'DeWalt', 'ЗУБР', 'Metabo'], ['Дрель', 'Шуруповёрт', 'Лобзик', 'Шлифмашина', 'Перфоратор'], ['18 В', 'аккумуляторный', 'профессиональный', 'с кейсом']),
    'Освещение': (['Gauss', 'Navigator', 'ЭРА', 'Camelion', 'Philips'], ['Лампа LED', 'Настольный светильник', 'Прожектор', 'Бра', 'Лента LED'], ['тёплый свет', '12 Вт', '4000 К', 'белый']),
    'Канцтовары': (['Brauberg', 'ErichKrause', 'Berlingo', 'Hatber', 'Pilot'], ['Блокнот', 'Ручка', 'Папка', 'Маркер', 'Тетрадь'], ['А4', 'синий', 'набор 12 шт.', '80 листов']),
    'Мебель': (['IKEA', 'Бюрократ', 'TetChair', 'Woodville', 'Stool Group'], ['Стол', 'Стул', 'Шкаф', 'Кресло', 'Стеллаж'], ['дуб', 'чёрный', 'компактный', '120 см']),
    'Спортивные товары': (['Demix', 'Nike', 'Adidas', 'Puma', 'Reebok'], ['Мяч', 'Коврик', 'Гантель', 'Рюкзак', 'Эспандер'], ['5 кг', 'универсальный', 'чёрный', 'размер M']),
    'Одежда': (['Nike', 'Adidas', 'Puma', 'Columbia', 'Outventure'], ['Футболка', 'Толстовка', 'Куртка', 'Брюки', 'Жилет'], ['размер S', 'размер M', 'размер L', 'чёрный']),
    'Обувь': (['Nike', 'Adidas', 'Puma', 'Skechers', 'Reebok'], ['Кроссовки', 'Ботинки', 'Кеды', 'Сандалии', 'Сапоги'], ['размер 39', 'размер 41', 'размер 43', 'белый']),
    'Автотовары': (['Bosch', 'Philips', 'Airline', 'AVS', 'Goodyear'], ['Компрессор', 'Щётки стеклоочистителя', 'Зарядное устройство', 'Коврик', 'Автолампа'], ['12 В', 'универсальный', 'комплект', 'чёрный']),
}

COMPANY_ROOTS = ['Север', 'Вектор', 'Горизонт', 'Альянс', 'Орион', 'Пром', 'Восток', 'Нева', 'Лидер', 'Атлас', 'Гранд', 'Прайм', 'Балтика', 'Меридиан', 'Спектр', 'Форвард', 'Каскад', 'Сириус', 'Регион', 'Магистраль']
COMPANY_ENDINGS = ['Трейд', 'Снаб', 'Опт', 'Логистик', 'Групп', 'Маркет', 'Поставка', 'Ресурс', 'Партнёр', 'Торг']


def category_names(count):
    names = list(CATEGORY_PRODUCTS)
    if count > len(names):
        raise ValueError(f'CATEGORY_COUNT must be <= {len(names)} for this name dictionary')
    return names[:count]


def product_name(category, rng, unique_number):
    brands, kinds, details = CATEGORY_PRODUCTS[category]
    brand = rng.choice(brands)
    kind = rng.choice(kinds)
    detail = rng.choice(details)
    # A catalog-style model code ensures unique names without placeholder "Product N".
    return f'{kind} {brand} {detail} {unique_number:04d}'


def supplier_name(rng, unique_number):
    form = rng.choice(['ООО', 'ООО', 'АО'])
    root = COMPANY_ROOTS[(unique_number - 1) % len(COMPANY_ROOTS)]
    ending = COMPANY_ENDINGS[((unique_number - 1) // len(COMPANY_ROOTS)) % len(COMPANY_ENDINGS)]
    return f'{form} «{root}{ending}{f"-{unique_number}" if unique_number > len(COMPANY_ROOTS) * len(COMPANY_ENDINGS) else ""}»'


def updated_product_name(current_name, rng):
    # Replace the catalog characteristic with a revision while keeping a plausible name.
    return f'{current_name} (обновлённая версия)' if '(обновлённая версия)' not in current_name else current_name.replace('(обновлённая версия)', '(новая серия)')


def updated_supplier_name(current_name):
    if current_name.startswith('ООО '):
        return 'АО ' + current_name[4:]
    if current_name.startswith('АО '):
        return 'ООО ' + current_name[3:]
    return current_name + ' Групп'


CITIES = [
    ('Москва', 'Дмитровское шоссе'), ('Санкт-Петербург', 'Пулковское шоссе'),
    ('Казань', 'улица Техническая'), ('Екатеринбург', 'улица Монтажников'),
    ('Новосибирск', 'улица Станционная'), ('Краснодар', 'Ростовское шоссе'),
    ('Самара', 'Заводское шоссе'), ('Нижний Новгород', 'Московское шоссе'),
    ('Ростов-на-Дону', 'улица Доватора'), ('Пермь', 'улица Промышленная'),
    ('Уфа', 'Индустриальное шоссе'), ('Воронеж', 'улица Дорожная'),
    ('Тюмень', 'улица Республики'), ('Челябинск', 'Троицкий тракт'),
    ('Омск', 'улица 10 лет Октября'),
]


def storage_info(rng, unique_number):
    city, street = CITIES[(unique_number - 1) % len(CITIES)]
    kind = rng.choice(['Склад', 'Распределительный центр', 'Логистический центр'])
    name = f'{kind} {city}'
    if unique_number > len(CITIES):
        name += f' №{unique_number}'
    address = f'г. {city}, {street}, д. {rng.randint(1, 180)}'
    return name, address

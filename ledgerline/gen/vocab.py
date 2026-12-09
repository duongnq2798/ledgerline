"""Static vocabulary. No randomness here: entities.py draws from these lists."""

VN_SURNAMES = ("Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng",
               "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý")
VN_MIDDLE = ("Văn", "Thị", "Hữu", "Đức", "Minh", "Thanh", "Ngọc", "Quang", "Thu", "Hoàng")
VN_GIVEN = ("An", "Bình", "Châu", "Dũng", "Giang", "Hà", "Hải", "Hạnh", "Hiếu", "Hòa", "Hùng",
            "Hương", "Khánh", "Lan", "Linh", "Long", "Mai", "Nam", "Nga", "Phong", "Phúc", "Quân",
            "Sơn", "Tâm", "Thảo", "Trang", "Tuấn", "Việt", "Yến", "Thủy")
VN_COMPANY_FORMS = ("Công ty TNHH", "Công ty Cổ phần", "Công ty TNHH MTV", "Doanh nghiệp tư nhân")
VN_INDUSTRIES = ("Thương mại", "Dịch vụ", "Xây dựng", "Thực phẩm", "Logistics", "Công nghệ",
                 "Vận tải", "Xuất nhập khẩu", "Dược phẩm", "May mặc")
VN_BRANDS = ("Thành Đạt", "Phú Hưng", "Minh Long", "Sao Việt", "Hòa Bình", "Đại Phát", "An Khang",
             "Tân Tiến", "Hưng Thịnh", "Kim Long", "Việt Hoàng", "Nam Á", "Thuỷ Tiên")
VN_SHOP_PREFIX = ("Cửa hàng", "Tạp hóa", "Quán", "Siêu thị mini", "Nhà thuốc")
VN_STREETS = ("Lê Lợi", "Nguyễn Huệ", "Trần Hưng Đạo", "Hai Bà Trưng", "Lý Thường Kiệt",
              "Điện Biên Phủ", "Cách Mạng Tháng Tám", "Võ Văn Tần", "Nguyễn Trãi", "Phan Đình Phùng",
              "Lê Duẩn", "Hoàng Diệu")
VN_WARDS = ("Phường Bến Thành", "Phường Sài Gòn", "Phường Tân Định", "Phường Hoàn Kiếm",
            "Phường Ba Đình", "Phường Hải Châu", "Phường Ninh Kiều", "Xã Bình Chánh",
            "Phường Thủ Dầu Một", "Phường Biên Hòa")
VN_PROVINCES = ("TP. Hồ Chí Minh", "TP. Hà Nội", "TP. Đà Nẵng", "TP. Hải Phòng", "TP. Cần Thơ",
                "Tỉnh Đồng Nai", "Tỉnh Bắc Ninh")

EN_BRAND_A = ("Pacific", "Golden", "Northern", "Silverline", "Harbor", "Atlas", "Evergreen",
              "Summit", "Bluewater", "Crescent", "Redwood", "Orion")
EN_BRAND_B = ("Trading", "Logistics", "Textiles", "Electronics", "Industries", "Foods",
              "Components", "Supply", "Manufacturing", "Commodities")
EN_SUFFIX = ("Ltd.", "LLC", "Co., Ltd.", "Inc.", "Pte. Ltd.", "GmbH")
EN_SHOP_PREFIX = ("Corner", "Daily", "Metro", "Main Street", "Parkside")

COUNTRIES = {
    "VN": {"name": "Vietnam", "port": "Ho Chi Minh City (Cat Lai)", "tax_label": "Tax code",
           "cities": (("Ho Chi Minh City", "700000"), ("Hanoi", "100000"), ("Haiphong", "180000")),
           "streets": ("Nguyen Hue Blvd", "Le Loi St", "Tran Hung Dao St", "Vo Van Kiet Ave")},
    "CN": {"name": "China", "port": "Shenzhen (Yantian)", "tax_label": "USCC",
           "cities": (("Shenzhen, Guangdong", "518000"), ("Ningbo, Zhejiang", "315000"),
                      ("Guangzhou, Guangdong", "510000")),
           "streets": ("Shennan Road", "Zhongshan Road", "Jiefang Road", "Huangpu Avenue")},
    "SG": {"name": "Singapore", "port": "Singapore", "tax_label": "UEN",
           "cities": (("Singapore", "049315"), ("Singapore", "228208")),
           "streets": ("Robinson Road", "Orchard Road", "Tanjong Pagar Road", "Jurong Port Road")},
    "KR": {"name": "South Korea", "port": "Busan", "tax_label": "BRN",
           "cities": (("Busan", "48939"), ("Seoul", "04524")),
           "streets": ("Jungang-daero", "Teheran-ro", "Haeun-daero")},
    "JP": {"name": "Japan", "port": "Yokohama", "tax_label": "Registration No.",
           "cities": (("Osaka", "530-0001"), ("Yokohama", "231-0002")),
           "streets": ("Umeda 2-chome", "Minatomirai 3-chome", "Honcho 4-chome")},
    "US": {"name": "United States", "port": "Los Angeles", "tax_label": "EIN",
           "cities": (("Los Angeles, CA", "90012"), ("Long Beach, CA", "90802"),
                      ("Seattle, WA", "98104")),
           "streets": ("W 7th St", "Ocean Blvd", "Pine St", "Harbor Ave")},
    "DE": {"name": "Germany", "port": "Hamburg", "tax_label": "VAT ID",
           "cities": (("Hamburg", "20457"), ("Bremen", "28195")),
           "streets": ("Am Sandtorkai", "Hafenstrasse", "Steinstrasse")},
}

# (description, HS code, unit, (min unit price, max unit price) in minor units)
TRADE_GOODS = (
    ("Cotton T-shirts, knitted", "6109.10", "pcs", (180, 650)),
    ("Men's denim trousers", "6203.42", "pcs", (600, 1800)),
    ("Frozen shrimp, peeled and deveined", "0306.17", "kg", (700, 1600)),
    ("Robusta coffee beans, green", "0901.11", "kg", (250, 520)),
    ("Cashew nuts, shelled W320", "0801.32", "kg", (600, 1100)),
    ("Wooden dining chairs", "9401.61", "pcs", (2500, 8000)),
    ("LED panel lights 40W", "9405.11", "pcs", (450, 1500)),
    ("Lithium-ion battery packs 48V", "8507.60", "sets", (9000, 30000)),
    ("Nitrile examination gloves", "4015.19", "cartons", (1800, 4200)),
    ("Stainless steel kitchen sinks", "7324.10", "pcs", (2200, 7500)),
    ("Jasmine rice, 5% broken", "1006.30", "MT", (48000, 72000)),
    ("Polyester filament yarn 150D", "5402.33", "kg", (120, 260)),
    ("Ceramic floor tiles 60x60 cm", "6907.21", "cartons", (700, 1600)),
    ("Bicycle tires 26 inch", "4011.50", "pcs", (250, 900)),
    ("Phone cases, TPU", "3926.90", "pcs", (40, 180)),
)

VN_RECEIPT_ITEMS = (
    ("Cà phê sữa đá", 29000), ("Bạc xỉu", 32000), ("Trà đào cam sả", 45000),
    ("Bánh mì thịt nướng", 25000), ("Phở bò tái", 55000), ("Cơm tấm sườn bì chả", 50000),
    ("Nước suối 500ml", 8000), ("Sữa tươi tiệt trùng 1L", 32000),
    ("Giấy in A4 70gsm (ram)", 68000), ("Bút bi xanh (hộp 20 cây)", 60000),
    ("Nước rửa chén 750ml", 38000), ("Gạo ST25 túi 5kg", 180000),
    ("Trứng gà (vỉ 10 quả)", 35000), ("Khăn giấy hộp", 22000), ("Pin AA (vỉ 4 viên)", 48000),
)
EN_RECEIPT_ITEMS = (
    ("Americano", 450), ("Latte, oat milk", 575), ("Bagel with cream cheese", 395),
    ("Turkey sandwich", 895), ("Bottled water", 199), ("Printer paper, letter (ream)", 1299),
    ("USB-C cable, 1 m", 1499), ("Ballpoint pens (12-pack)", 649), ("AA batteries (4-pack)", 799),
    ("Paper towels", 499),
)
SAAS_ITEMS = (
    ("Team plan - monthly subscription", 4900), ("Additional seats", 1200),
    ("Cloud storage add-on, 1 TB", 999), ("API usage overage (per 1,000 calls)", 150),
    ("Premium support - monthly", 19900), ("Domain renewal, 1 year", 1599),
)
# (description, unit, unit price VND)
VN_EINVOICE_GOODS = (
    ("Thép cuộn cán nóng", "tấn", 15500000), ("Xi măng PCB40", "bao", 92000),
    ("Dịch vụ vận chuyển nội địa", "chuyến", 3500000), ("Máy in laser đen trắng", "cái", 4250000),
    ("Giấy A4 70gsm", "ram", 68000), ("Dịch vụ tư vấn kế toán", "tháng", 5000000),
    ("Bàn làm việc gỗ công nghiệp", "cái", 1850000), ("Dầu nhớt động cơ 4L", "can", 420000),
    ("Phần mềm quản lý bán hàng (bản quyền 1 năm)", "gói", 6000000),
    ("Ống nhựa PVC D90", "mét", 56000),
)

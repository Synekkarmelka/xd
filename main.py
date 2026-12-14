import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime
import os
import psycopg2
import aiohttp
import time

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ==========================================================
#               KONFIGURACJA ID (ZIELONA GÓRA RP)
# ==========================================================
ALLOWED_GUILD_ID = int(os.getenv("GUILD_ID", 0))

# --- KANAŁY PANELE ---
ID_KANAL_URZAD = 1581674531280650391
ID_KANAL_REJESTRACJA = 1579187065814388966
ID_KANAL_WERYFIKACJA = 1582072784022937691

# --- ROLE I LOGI ---
ID_ROLA_ZWERYFIKOWANY = 1582073368725823501
ID_KANAL_DOWOD_LOG = 1579187065814388965
ID_KANAL_ADMIN_USUN = 1582073746553049220
ID_ROLA_POSTAC_1 = 1579187063599792299
ID_ROLA_POSTAC_2 = 1579187063599792298
ID_KANAL_POJAZD_LOG = 1579187065814388966

# --- FRAKCJE / POLICJA ---
ID_ROLA_MANDAT = 1579187063813570668
ID_KANAL_MANDAT = 1579187066535936030
ID_KANAL_WYROK = 1579187066116247561

# --- MODERACJA ---
ID_ROLA_BAN = 1579187063918694432
ID_KANAL_BAN = 1579187067173208103

ROBLOX_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko)",
    "Accept": "application/json"
}

pending_vehicle_images = {}

# ==========================================================
#                   BAZA DANYCH (POSTGRESQL)
# ==========================================================

def get_db_conn():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

def init_db():
    for _ in range(5):
        try:
            conn = get_db_conn(); cur = conn.cursor()
            cur.execute('''CREATE TABLE IF NOT EXISTS characters (id SERIAL PRIMARY KEY, user_id BIGINT, name TEXT, roblox TEXT, origin TEXT, age TEXT, dreams TEXT)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS vehicles (id SERIAL PRIMARY KEY, char_id INTEGER REFERENCES characters(id) ON DELETE CASCADE, brand TEXT, plate TEXT, color TEXT, image_url TEXT)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS verified_users (user_id BIGINT PRIMARY KEY, roblox_nick TEXT)''')
            conn.commit(); cur.close(); conn.close()
            print("✅ Baza danych połączona i gotowa.")
            return True
        except:
            print("⚠️ Czekam na bazę PostgreSQL...")
            time.sleep(5)
    return False

# ==========================================================
#                   NARZĘDZIA I API
# ==========================================================

async def get_roblox_user_info(roblox_input):
    clean_nick = str(roblox_input).replace("@", "").strip()
    async with aiohttp.ClientSession(headers=ROBLOX_HEADERS) as session:
        user_id = None
        if clean_nick.isdigit():
            user_id = int(clean_nick)
        else:
            async with session.post("https://users.roblox.com/v1/usernames/users", json={"usernames": [clean_nick], "excludeBannedUsers": False}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if "data" in data and len(data["data"]) > 0:
                        user_id = data["data"][0]["id"]
                        clean_nick = data["data"][0]["name"]
        
        if not user_id: return None, None, None
        async with session.get(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size=150x150&format=Png") as resp:
            thumb = await resp.json()
            avatar_url = thumb["data"][0]["imageUrl"] if thumb.get("data") else None
        return user_id, clean_nick, avatar_url

async def update_character_roles(member: discord.Member):
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (member.id,))
    count = cur.fetchone()[0]; cur.close(); conn.close()
    r1, r2 = member.guild.get_role(ID_ROLA_POSTAC_1), member.guild.get_role(ID_ROLA_POSTAC_2)
    try:
        if count >= 1 and r1: await member.add_roles(r1)
        if count >= 2 and r2: await member.add_roles(r2)
    except: pass

def is_allowed_guild(interaction: discord.Interaction):
    return interaction.guild_id == ALLOWED_GUILD_ID

# ==========================================================
#                   WIDOKI (INTERFEJS)
# ==========================================================

class RobloxConfirmView(discord.ui.View):
    def __init__(self, user_id: int, clean_nick: str, avatar_url: str):
        super().__init__(timeout=300); self.uid = user_id; self.nick = clean_nick; self.av = avatar_url

    @discord.ui.button(label="Tak, to mój profil", style=discord.ButtonStyle.success, emoji="✅")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
        if role: await interaction.user.add_roles(role)
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("INSERT INTO verified_users (user_id, roblox_nick) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET roblox_nick = %s", (interaction.user.id, self.nick, self.nick))
        conn.commit(); cur.close(); conn.close()
        embed = discord.Embed(title="✅ WERYFIKACJA ZAKOŃCZONA", description=f"Powiązano profil Roblox: **{self.nick}**.", color=discord.Color.green())
        if self.av: embed.set_thumbnail(url=self.av)
        await interaction.response.edit_message(embed=embed, view=None)

    @discord.ui.button(label="Wybierz inny", style=discord.ButtonStyle.secondary, emoji="🔄")
    async def retry(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RobloxNickModal())

class RobloxNickModal(discord.ui.Modal, title="Weryfikacja Zielona Góra RP"):
    nick = discord.ui.TextInput(label="Podaj Nick Roblox (z @)", placeholder="@Nick")
    async def on_submit(self, i: discord.Interaction):
        uid, nick, av = await get_roblox_user_info(self.nick.value)
        if not uid: return await i.response.send_message("❌ Nie znaleziono profilu!", ephemeral=True)
        e = discord.Embed(title="Czy to Twój profil?", description=f"Nick: **{nick}**\nID: `{uid}`", color=discord.Color.blue())
        if av: e.set_thumbnail(url=av)
        await i.response.send_message(embed=e, view=RobloxConfirmView(uid, nick, av), ephemeral=True)

class VerificationInitView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Weryfikuj się", style=discord.ButtonStyle.success, emoji="🛡️", custom_id="v_start")
    async def verify(self, i: discord.Interaction, b: discord.ui.Button):
        await i.response.send_modal(RobloxNickModal())

class UrzadView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="Wyrób dowód", style=discord.ButtonStyle.success, emoji="🪪", custom_id="u_wyrob")
    async def wyrob(self, i: discord.Interaction, b: discord.ui.Button):
        if i.guild.get_role(ID_ROLA_ZWERYFIKOWANY) not in i.user.roles:
            return await i.response.send_message("❌ Najpierw przejdź weryfikację!", ephemeral=True)
        
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (i.user.id,))
        if cur.fetchone()[0] >= 2: return await i.response.send_message("❌ Możesz mieć tylko 2 postacie!", ephemeral=True)
        
        class CreateModal(discord.ui.Modal, title="Tworzenie Dowodu"):
            imie = discord.ui.TextInput(label="Imię i Nazwisko", placeholder="Jan Kowalski")
            poch = discord.ui.TextInput(label="Pochodzenie", placeholder="np. Polska")
            wiek = discord.ui.TextInput(label="Wiek", placeholder="25")
            cechy = discord.ui.TextInput(label="Cechy i Marzenia", style=discord.TextStyle.paragraph)

            async def on_submit(self, mi: discord.Interaction):
                c = get_db_conn(); cu = c.cursor()
                cu.execute("SELECT roblox_nick FROM verified_users WHERE user_id = %s", (mi.user.id,))
                res = cu.fetchone()
                if not res: return await mi.response.send_message("❌ Błąd weryfikacji danych!", ephemeral=True)
                r_nick = res[0]
                cu.execute("INSERT INTO characters (user_id, name, roblox, origin, age, dreams) VALUES (%s,%s,%s,%s,%s,%s)", (mi.user.id, self.imie.value, r_nick, self.poch.value, self.wiek.value, self.cechy.value))
                c.commit(); cu.close(); c.close()
                await update_character_roles(mi.user)
                
                log = mi.guild.get_channel(ID_KANAL_DOWOD_LOG)
                if log:
                    _, _, av = await get_roblox_user_info(r_nick)
                    le = discord.Embed(title="🪪 URZĄD MIASTA - NOWY DOWÓD", color=discord.Color.blue())
                    le.add_field(name="Obywatel", value=mi.user.mention, inline=True)
                    le.add_field(name="Postać", value=self.imie.value, inline=True)
                    le.add_field(name="Roblox", value=f"`{r_nick}`", inline=True)
                    le.add_field(name="Wiek", value=self.wiek.value, inline=True)
                    if av: le.set_thumbnail(url=av)
                    await log.send(embed=le)
                await mi.response.send_message("✅ Pomyślnie utworzono postać!", ephemeral=True)
        await i.response.send_modal(CreateModal())

    @discord.ui.button(label="Moje dane", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="u_dane")
    async def moje_dane(self, i: discord.Interaction, b: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (i.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows: return await i.response.send_message("❌ Nie masz żadnej postaci.", ephemeral=True)
        e = discord.Embed(title="📋 Twoje Dane Postaci", color=discord.Color.blue())
        for r in rows: e.add_field(name=f"👤 {r[0]}", value=f"**Roblox:** {r[1]}\n**Wiek:** {r[3]}\n**Pochodzenie:** {r[2]}", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)

class RejestracjaView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="Zarejestruj pojazd", style=discord.ButtonStyle.success, emoji="🚗", custom_id="r_reg")
    async def reg(self, i: discord.Interaction, b: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (i.user.id,))
        chars = cur.fetchall(); cur.close(); conn.close()
        if not chars: return await i.response.send_message("❌ Najpierw stwórz postać w urzędzie!", ephemeral=True)

        class SelectChar(discord.ui.Select):
            def __init__(self, options): super().__init__(placeholder="Wybierz postać dla pojazdu...", options=options)
            async def callback(self, si: discord.Interaction):
                cid, cn = self.values[0].split("|")
                class VehModal(discord.ui.Modal, title="Dane Pojazdu"):
                    ma = discord.ui.TextInput(label="Marka")
                    mo = discord.ui.TextInput(label="Model")
                    ko = discord.ui.TextInput(label="Kolor")
                    ta = discord.ui.TextInput(label="Tablice")
                    async def on_submit(self, vi: discord.Interaction):
                        pending_vehicle_images[vi.user.id] = {"cid": int(cid), "ma": self.ma.value, "mo": self.mo.value, "ko": self.ko.value, "ta": self.ta.value.upper()}
                        await vi.response.send_message("✅ Formularz zapisany. Teraz użyj komendy `/dodaj_zdjecie` i załącz plik zdjęcia pojazdu.", ephemeral=True)
                await si.response.send_modal(VehModal())

        v = discord.ui.View(); v.add_item(SelectChar([discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in chars]))
        await i.response.send_message("Wybierz tożsamość:", view=v, ephemeral=True)

# ==========================================================
#                   BOT I KOMENDY
# ==========================================================

class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all())
    async def setup_hook(self):
        init_db()
        self.add_view(VerificationInitView())
        self.add_view(UrzadView())
        self.add_view(RejestracjaView())

bot = MyBot()

@bot.command(name="sync")
@commands.has_permissions(administrator=True)
async def sync_cmd(ctx):
    await bot.http.bulk_upsert_global_commands(bot.user.id, [])
    bot.tree.copy_global_to(guild=ctx.guild)
    synced = await bot.tree.sync(guild=ctx.guild)
    await ctx.send(f"✅ Zsynchronizowano {len(synced)} komend. Duplikaty globalne zostały usunięte.")

@bot.tree.command(name="dodaj_zdjecie", description="Dodaj zdjęcie do pojazdu (PRZECIĄGNIJ PLIK)")
async def dodaj_zdjecie(i: discord.Interaction, plik: discord.Attachment):
    data = pending_vehicle_images.get(i.user.id)
    if not data: return await i.response.send_message("❌ Najpierw wypełnij formularz przyciskiem 'Zarejestruj pojazd'!", ephemeral=True)
    
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO vehicles (char_id, brand, plate, color, image_url) VALUES (%s,%s,%s,%s,%s)", (data["cid"], f"{data['ma']} {data['mo']}", data["ta"], data["ko"], plik.url))
    conn.commit(); cur.close(); conn.close()

    log = i.guild.get_channel(ID_KANAL_POJAZD_LOG)
    if log:
        le = discord.Embed(title="🚗 NOWA REJESTRACJA POJAZDU", color=discord.Color.green())
        le.add_field(name="Właściciel", value=i.user.mention, inline=True)
        le.add_field(name="Pojazd", value=f"{data['ma']} {data['mo']}", inline=True)
        le.add_field(name="Tablice", value=f"`{data['ta']}`", inline=True)
        le.add_field(name="Kolor", value=data["ko"], inline=True)
        le.set_image(url=plik.url)
        await log.send(embed=le)

    del pending_vehicle_images[i.user.id]
    await i.response.send_message("✅ Pojazd został pomyślnie zarejestrowany ze zdjęciem!", ephemeral=True)

@bot.tree.command(name="weryfikacja")
@app_commands.check(is_allowed_guild)
async def weryf_cmd(i: discord.Interaction):
    if not i.user.guild_permissions.administrator: return
    e = discord.Embed(title="SYSTEM WERYFIKACJI", description="Kliknij przycisk poniżej, aby połączyć konto Roblox.", color=discord.Color.blue())
    await i.channel.send(embed=e, view=VerificationInitView())
    await i.response.send_message("✅ Panel wysłany.", ephemeral=True)

@bot.tree.command(name="urzad")
@app_commands.check(is_allowed_guild)
async def urzad_cmd(i: discord.Interaction):
    if not i.user.guild_permissions.administrator: return
    e = discord.Embed(title="🪪 URZĄD MIASTA - ZIELONA GÓRA", description="Tutaj możesz stworzyć swoją tożsamość.", color=discord.Color.blue())
    await i.channel.send(embed=e, view=UrzadView())
    await i.response.send_message("✅ Panel urzędu wysłany.", ephemeral=True)

@bot.tree.command(name="rejestracja")
@app_commands.check(is_allowed_guild)
async def rej_cmd(i: discord.Interaction):
    if not i.user.guild_permissions.administrator: return
    e = discord.Embed(title="🚗 REJESTRACJA POJAZDÓW", description="Zarejestruj swoje auto w systemie.", color=discord.Color.green())
    await i.channel.send(embed=e, view=RejestracjaView())
    await i.response.send_message("✅ Panel rejestracji wysłany.", ephemeral=True)

@bot.command(name="sprawdz-postacie")
async def sprawdz_txt(ctx, member: discord.Member):
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("SELECT name, roblox, age FROM characters WHERE user_id = %s", (member.id,))
    rows = cur.fetchall(); cur.close(); conn.close()
    if not rows: return await ctx.send(f"❌ Obywatel {member.display_name} nie ma zarejestrowanych postaci.")
    e = discord.Embed(title=f"Postacie obywatela {member.display_name}", color=discord.Color.blue())
    for r in rows: e.add_field(name=f"👤 {r[0]}", value=f"Roblox: `{r[1]}` | Wiek: {r[2]}", inline=False)
    await ctx.send(embed=e)

@bot.tree.command(name="mandat")
@app_commands.check(is_allowed_guild)
async def mandat(i: discord.Interaction, otrzymujacy: discord.Member, kwota: int, powod: str):
    if i.guild.get_role(ID_ROLA_MANDAT) not in i.user.roles: return await i.response.send_message("Brak uprawnień.", ephemeral=True)
    e = discord.Embed(title="🚨 MANDAT KARNY", color=discord.Color.red(), timestamp=datetime.now())
    e.add_field(name="Funkcjonariusz", value=i.user.mention); e.add_field(name="Obywatel", value=otrzymujacy.mention)
    e.add_field(name="Kwota", value=f"{kwota} ZŁ", inline=False); e.add_field(name="Powód", value=powod)
    await i.guild.get_channel(ID_KANAL_MANDAT).send(content=otrzymujacy.mention, embed=e)
    await i.response.send_message("✅ Wystawiono mandat.", ephemeral=True)

@bot.tree.command(name="wyrok")
@app_commands.check(is_allowed_guild)
async def wyrok(i: discord.Interaction, otrzymujacy: discord.Member, miesiace: int, powod: str):
    if i.guild.get_role(ID_ROLA_MANDAT) not in i.user.roles: return await i.response.send_message("Brak uprawnień.", ephemeral=True)
    e = discord.Embed(title="⚖️ WYROK SĄDOWY", color=discord.Color.dark_red())
    e.add_field(name="Oskarżony", value=otrzymujacy.mention); e.add_field(name="Odsiadka", value=f"{miesiace} miesięcy")
    e.add_field(name="Zarzuty", value=powod, inline=False)
    await i.guild.get_channel(ID_KANAL_WYROK).send(content=otrzymujacy.mention, embed=e)
    await i.response.send_message("✅ Wyrok zarejestrowany.", ephemeral=True)

@bot.tree.command(name="ban")
@app_commands.check(is_allowed_guild)
async def ban_cmd(i: discord.Interaction, nick_roblox: str, powod: str, czas: str):
    if i.guild.get_role(ID_ROLA_BAN) not in i.user.roles: return await i.response.send_message("Brak uprawnień.", ephemeral=True)
    e = discord.Embed(title="🔨 BLOKADA SERWEROWA", color=discord.Color.dark_purple())
    e.add_field(name="Użytkownik", value=nick_roblox); e.add_field(name="Czas", value=czas)
    e.add_field(name="Powód", value=powod, inline=False)
    await i.guild.get_channel(ID_KANAL_BAN).send(embed=e)
    await i.response.send_message("✅ Ban zarejestrowany.", ephemeral=True)

@bot.event
async def on_ready():
    await bot.change_presence(activity=discord.CustomActivity(name="Zielona Góra RP"))
    print(f"✅ Bot Zielona Góra RP Online: {bot.user}")

bot.run(os.getenv("DISCORD") or os.getenv("TOKEN"))

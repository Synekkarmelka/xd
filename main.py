import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime
import os
import psycopg2
import aiohttp

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ==========================================================
#               KONFIGURACJA ID (ZIELONA GÓRA RP)
# ==========================================================
ALLOWED_GUILD_ID = int(os.getenv("GUILD_ID", 0))

# --- KANAŁY URZĘDU I REJESTRACJI ---
ID_KANAL_URZAD = 1581674531280650391
ID_KANAL_REJESTRACJA = 1579187065814388966

# --- WERYFIKACJA ---
ID_KANAL_WERYFIKACJA = 1582072784022937691
ID_ROLA_ZWERYFIKOWANY = 1582073368725823501

# --- DOWÓD I POSTACIE ---
ID_KANAL_DOWOD_LOG = 1579187065814388965
ID_KANAL_ADMIN_USUN = 1582073746553049220
ID_ROLA_POSTAC_1 = 1579187063599792299
ID_ROLA_POSTAC_2 = 1579187063599792298

# --- POJAZDY ---
ID_KANAL_POJAZD_LOG = 1579187065814388966

# --- FRAKCJE / POLICJA ---
ID_ROLA_MANDAT = 1579187063813570668
ID_KANAL_MANDAT = 1579187066535936030
ID_KANAL_WYROK = 1579187066116247561

# --- MODERACJA / ADMINISTRACJA ---
ID_ROLA_BAN = 1579187063918694432
ID_KANAL_BAN = 1579187067173208103

ROBLOX_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "application/json"
}

def is_allowed_guild(interaction: discord.Interaction):
    if ALLOWED_GUILD_ID == 0:
        return True
    return interaction.guild_id == ALLOWED_GUILD_ID

# Tymczasowy słownik do przechowywania danych pojazdu przed dodaniem zdjęcia
pending_vehicle_images = {}

# --- API ROBLOX ---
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
        
        if not user_id:
            return None, None, None

        avatar_url = None
        async with session.get(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size=150x150&format=Png") as resp:
            if resp.status == 200:
                thumb_data = await resp.json()
                if "data" in thumb_data and thumb_data["data"]:
                    avatar_url = thumb_data["data"][0]["imageUrl"]

        return user_id, clean_nick, avatar_url

# --- BAZA DANYCH ---
def get_db_conn():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

def init_db():
    conn = get_db_conn()
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS characters (
        id SERIAL PRIMARY KEY, user_id BIGINT, name TEXT, roblox TEXT, 
        origin TEXT, age TEXT, dreams TEXT)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS vehicles (
        id SERIAL PRIMARY KEY, char_id INTEGER REFERENCES characters(id) ON DELETE CASCADE, 
        brand TEXT, plate TEXT, color TEXT, image_url TEXT)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS verified_users (
        user_id BIGINT PRIMARY KEY, roblox_nick TEXT)''')
    conn.commit()
    cur.close()
    conn.close()

async def update_character_roles(member: discord.Member):
    conn = get_db_conn()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (member.id,))
    count = cur.fetchone()[0]
    cur.close()
    conn.close()

    r1 = member.guild.get_role(ID_ROLA_POSTAC_1)
    r2 = member.guild.get_role(ID_ROLA_POSTAC_2)

    try:
        if count >= 1 and r1 and r1 not in member.roles:
            await member.add_roles(r1)
        elif count == 0 and r1 and r1 in member.roles:
            await member.remove_roles(r1)

        if count >= 2 and r2 and r2 not in member.roles:
            await member.add_roles(r2)
        elif count < 2 and r2 and r2 in member.roles:
            await member.remove_roles(r2)
    except:
        pass

# --- WERYFIKACJA ---
class RobloxConfirmView(discord.ui.View):
    def __init__(self, user_id: int, clean_nick: str, avatar_url: str):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.clean_nick = clean_nick
        self.avatar_url = avatar_url

    @discord.ui.button(label="Tak, to mój profil", style=discord.ButtonStyle.success, emoji="✅")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
        if role:
            await interaction.user.add_roles(role)
        
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("INSERT INTO verified_users (user_id, roblox_nick) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET roblox_nick = %s", 
                    (interaction.user.id, self.clean_nick, self.clean_nick))
        conn.commit(); cur.close(); conn.close()

        embed = discord.Embed(
            title="✅ WERYFIKACJA ZAKOŃCZONA",
            description=f"Twoje konto Roblox **{self.clean_nick}** zostało pomyślnie powiązane z Zielona Góra RP!",
            color=discord.Color.green()
        )
        if self.avatar_url:
            embed.set_thumbnail(url=self.avatar_url)
        self.stop()
        await interaction.response.edit_message(embed=embed, view=None)

    @discord.ui.button(label="Wybierz inny", style=discord.ButtonStyle.secondary, emoji="🔄")
    async def retry(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.send_modal(RobloxNickModal())

class RobloxNickModal(discord.ui.Modal, title="Weryfikacja Konta Roblox"):
    roblox_nick = discord.ui.TextInput(label="Nick Roblox (z @)", placeholder="@TwójNick", required=True)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        user_id, clean_nick, avatar_url = await get_roblox_user_info(self.roblox_nick.value)
        if not user_id:
            return await interaction.followup.send("❌ Nie znaleziono takiego profilu Roblox!", ephemeral=True)

        embed = discord.Embed(
            title="Potwierdź swój profil Roblox",
            description=f"Znaleziono profil:\n\n**Nick:** `{clean_nick}`\n**ID:** `{user_id}`\n\nCzy to na pewno Twój profil?",
            color=discord.Color.orange()
        )
        if avatar_url:
            embed.set_thumbnail(url=avatar_url)

        view = RobloxConfirmView(user_id, clean_nick, avatar_url)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

class VerificationInitView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Weryfikuj się", style=discord.ButtonStyle.success, emoji="🛡️", custom_id="btn_weryfikuj_zg")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RobloxNickModal())

# --- URZĄD - PANEL DOWODÓW ---
class UrzadView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Wyrób dowód", style=discord.ButtonStyle.success, emoji="🪪", custom_id="urzad_wyrob_dowod")
    async def wyrob(self, interaction: discord.Interaction, button: discord.ui.Button):
        verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
        if verified_role and verified_role not in interaction.user.roles:
            return await interaction.response.send_message("❌ Musisz najpierw przejść weryfikację!", ephemeral=True)

        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (interaction.user.id,))
        if cur.fetchone()[0] >= 2:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Masz już limit 2 postaci!", ephemeral=True)
        cur.close(); conn.close()

        class CreateModal(discord.ui.Modal, title="Tworzenie Postaci - Zielona Góra RP"):
            imie = discord.ui.TextInput(label="Imię i nazwisko", placeholder="np. Jan Kowalski", required=True)
            poch = discord.ui.TextInput(label="Pochodzenie", placeholder="np. Polska", required=True)
            wiek = discord.ui.TextInput(label="Wiek postaci", placeholder="np. 25", required=True)
            marz = discord.ui.TextInput(label="Marzenia i Cechy", style=discord.TextStyle.paragraph, required=True)

            async def on_submit(self, modal_int: discord.Interaction):
                await modal_int.response.defer(ephemeral=True)
                
                conn = get_db_conn(); cur = conn.cursor()
                cur.execute("SELECT roblox_nick FROM verified_users WHERE user_id = %s", (modal_int.user.id,))
                res = cur.fetchone()
                
                if not res:
                    cur.close(); conn.close()
                    return await modal_int.followup.send("❌ Najpierw musisz zweryfikować swoje konto Roblox za pomocą panelu weryfikacji!", ephemeral=True)
                
                r_name = res[0]
                cur.close(); conn.close()

                _, _, avatar_url = await get_roblox_user_info(r_name)

                c = get_db_conn(); cu = c.cursor()
                cu.execute("INSERT INTO characters (user_id, name, roblox, origin, age, dreams) VALUES (%s,%s,%s,%s,%s,%s)",
                           (modal_int.user.id, self.imie.value, r_name, self.poch.value, self.wiek.value, self.marz.value))
                c.commit(); cu.close(); c.close()
                await update_character_roles(modal_int.user)

                log_chan = modal_int.guild.get_channel(ID_KANAL_DOWOD_LOG)
                if log_chan:
                    emb_log = discord.Embed(title="🪪 Nowy Dowód Tożsamości", color=discord.Color.blue(), timestamp=datetime.now())
                    emb_log.add_field(name="Obywatel", value=modal_int.user.mention, inline=False)
                    emb_log.add_field(name="Imię i nazwisko", value=self.imie.value, inline=True)
                    emb_log.add_field(name="Nick Roblox", value=r_name, inline=True)
                    emb_log.add_field(name="Pochodzenie", value=self.poch.value, inline=True)
                    emb_log.add_field(name="Wiek", value=self.wiek.value, inline=True)
                    emb_log.add_field(name="Marzenia", value=self.marz.value, inline=False)
                    if avatar_url:
                        emb_log.set_thumbnail(url=avatar_url)
                    emb_log.set_footer(text="Urząd Miasta • Zielona Góra RP")
                    await log_chan.send(embed=emb_log)

                await modal_int.followup.send("✅ Postać została utworzona pomyślnie!", ephemeral=True)

        await interaction.response.send_modal(CreateModal())

    @discord.ui.button(label="Moje dane", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="urzad_moje_dane")
    async def moje_dane(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (interaction.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows:
            return await interaction.response.send_message("❌ Nie posiadasz jeszcze wyrobionego dowodu!", ephemeral=True)
        
        embed = discord.Embed(title=f"🪪 Twoje Karty Postaci", color=discord.Color.blue())
        for r in rows:
            _, _, avatar_url = await get_roblox_user_info(r[1])
            if avatar_url and not embed.thumbnail:
                embed.set_thumbnail(url=avatar_url)
            embed.add_field(name=f"👤 {r[0]}", value=f"• **Roblox:** `{r[1]}`\n• **Pochodzenie:** {r[2]}\n• **Wiek:** {r[3]}\n• **Marzenia:** {r[4]}", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

# --- REJESTRACJA POJAZDÓW - PANEL ---
class RejestracjaView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Zarejestruj pojazd", style=discord.ButtonStyle.success, emoji="🚗", custom_id="rej_zarejestruj")
    async def zarejestruj(self, interaction: discord.Interaction, button: discord.ui.Button):
        verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
        if verified_role and verified_role not in interaction.user.roles:
            return await interaction.response.send_message("❌ Musisz przejść weryfikację!", ephemeral=True)

        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (interaction.user.id,))
        chars = cur.fetchall()
        cur.close(); conn.close()
        
        if not chars:
            return await interaction.response.send_message("❌ Najpierw musisz wyrobić dowód w urzędzie!", ephemeral=True)

        class RegModal(discord.ui.Modal, title="Rejestracja Pojazdu"):
            m = discord.ui.TextInput(label="Marka", placeholder="np. Audi", required=True)
            model = discord.ui.TextInput(label="Model", placeholder="np. Rs6", required=True)
            k = discord.ui.TextInput(label="Kolor", placeholder="np. Szary", required=True)
            r = discord.ui.TextInput(label="Tablica rejestracyjna", placeholder="np. ZG 12345", required=True)

            def __init__(self, cid, cname):
                super().__init__()
                self.cid = cid
                self.cname = cname

            async def on_submit(self, modal_veh_int: discord.Interaction):
                pending_vehicle_images[modal_veh_int.user.id] = {
                    "cid": self.cid, "brand": self.m.value, "model": self.model.value, 
                    "color": self.k.value, "plate": self.r.value.upper(), "cname": self.cname
                }
                await modal_veh_int.response.send_message("✅ Formularz zapisany! Teraz dodaj zdjęcie pojazdu za pomocą komendy: `/dodaj_zdjecie [link_do_zdjecia]`", ephemeral=True)

        class SelectCharForCar(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz postać, na którą rejestrujesz auto...", options=options)
            async def callback(self, sel_i: discord.Interaction):
                cid, cname = self.values[0].split("|")
                await sel_i.response.send_modal(RegModal(int(cid), cname))

        v = discord.ui.View()
        v.add_item(SelectCharForCar([discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in chars]))
        await interaction.response.send_message("Wybierz tożsamość dla pojazdu:", view=v, ephemeral=True)

    @discord.ui.button(label="Moje pojazdy", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="rej_moje_pojazdy")
    async def moje_pojazdy(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (interaction.user.id,))
        chars = cur.fetchall()
        
        embed = discord.Embed(title="🚘 Twoje Zarejestrowane Pojazdy", color=discord.Color.blue())
        for cid, cname in chars:
            cur.execute("SELECT brand, plate, color, image_url FROM vehicles WHERE char_id = %s", (cid,))
            v_rows = cur.fetchall()
            v_txt = "\n".join([f"• 🚗 **{v[0]}** | Rej: `{v[1]}` | Kolor: {v[2]}" for v in v_rows]) if v_rows else "Brak aut."
            embed.add_field(name=f"Postać: {cname}", value=v_txt, inline=False)
        cur.close(); conn.close()
        await interaction.response.send_message(embed=embed, ephemeral=True)

# --- ADMIN VIEW (USUŃ POSTAĆ) ---
class AdminDeleteView(discord.ui.View):
    def __init__(self, user_id, char_id, char_name):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.char_id = char_id
        self.char_name = char_name

    @discord.ui.button(label="Zaakceptuj", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("DELETE FROM characters WHERE id = %s", (self.char_id,))
        conn.commit(); cur.close(); conn.close()
        
        try:
            guild = interaction.guild
            member = guild.get_member(self.user_id) or await guild.fetch_member(self.user_id)
            if member:
                await update_character_roles(member)
        except: pass

        user = await interaction.client.fetch_user(self.user_id)
        try:
            await user.send(f"✅ Twój wniosek o usunięcie postaci **{self.char_name}** został zaakceptowany.")
        except: pass
        await interaction.response.edit_message(content=f"✅ Usunięto postać **{self.char_name}**.", view=None)

    @discord.ui.button(label="Odrzuć", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        user = await interaction.client.fetch_user(self.user_id)
        try:
            await user.send(f"❌ Twój wniosek o usunięcie postaci **{self.char_name}** został odrzucony.")
        except: pass
        await interaction.response.edit_message(content=f"❌ Odrzucono wniosek o usunięcie **{self.char_name}**.", view=None)

# --- BOT ---
class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all())

    async def setup_hook(self):
        init_db()
        self.add_view(VerificationInitView())
        self.add_view(UrzadView())
        self.add_view(RejestracjaView())

bot = MyBot()

# --- KOMENDA !SYNC (GWARANTOWANA NAPRAWA DUPLIKATÓW I KOMEND) ---
@bot.command(name="sync")
@commands.has_permissions(administrator=True)
async def manual_sync(ctx):
    guild_id = ALLOWED_GUILD_ID if ALLOWED_GUILD_ID != 0 else ctx.guild.id
    guild = discord.Object(id=guild_id)

    # 1. Usunięcie komend globalnych z Discorda (usuwa duplikaty bez kasowania kodu w pamięci)
    await bot.http.bulk_upsert_global_commands(bot.user.id, [])

    # 2. Skopiowanie zarejestrowanych komend bezpośrednio do serwera i synchronizacja
    bot.tree.copy_global_to(guild=guild)
    synced = await bot.tree.sync(guild=guild)

    await ctx.send(f"✅ **Pomyślnie zsynchronizowano {len(synced)} komend dla tego serwera!** Duplikaty zostały usunięte. Jeśli komendy nie pojawią się od razu, zrestartuj aplikację Discord (Ctrl + R).")

# --- KOMENDA /WERYFIKACJA ---
@bot.tree.command(name="weryfikacja", description="Wysyła panel weryfikacyjny")
@app_commands.check(is_allowed_guild)
async def weryfikacja(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    channel = interaction.guild.get_channel(ID_KANAL_WERYFIKACJA)
    if not channel:
        return await interaction.response.send_message("❌ Nie znaleziono kanału.", ephemeral=True)

    embed = discord.Embed(
        title="System Weryfikacji Zielona Góra RP",
        description="Kliknij poniżej by się zweryfikować",
        color=discord.Color.blue()
    )
    embed.set_footer(text="Zielona Góra RP • Bezpieczeństwo")
    await channel.send(embed=embed, view=VerificationInitView())
    await interaction.response.send_message("✅ Wysłano panel weryfikacji.", ephemeral=True)

# --- KOMENDA /URZAD ---
@bot.tree.command(name="urzad", description="Wysyła panel urzędu (dowody osobiste)")
@app_commands.check(is_allowed_guild)
async def urzad(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    channel = interaction.guild.get_channel(ID_KANAL_URZAD)
    if not channel:
        return await interaction.response.send_message("❌ Nie znaleziono kanału urzędu.", ephemeral=True)

    embed = discord.Embed(
        title="🪪 URZĄD - DOWODY OSOBISTE",
        description="Wybierz przycisk, aby wyrobić dowód lub sprawdzić swoje dane.",
        color=discord.Color.dark_embed()
    )
    await channel.send(embed=embed, view=UrzadView())
    await interaction.response.send_message("✅ Panel urzędu został wysłany.", ephemeral=True)

# --- KOMENDA /REJESTRACJA ---
@bot.tree.command(name="rejestracja", description="Wysyła panel rejestracji pojazdów")
@app_commands.check(is_allowed_guild)
async def rejestracja(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    channel = interaction.guild.get_channel(ID_KANAL_REJESTRACJA)
    if not channel:
        return await interaction.response.send_message("❌ Nie znaleziono kanału rejestracji.", ephemeral=True)

    embed = discord.Embed(
        title="🚗 REJESTR POJAZDÓW",
        description="Wypełnij formularz, a następnie dodaj zdjęcie przez `/dodaj_zdjecie`.",
        color=discord.Color.green()
    )
    await channel.send(embed=embed, view=RejestracjaView())
    await interaction.response.send_message("✅ Panel rejestracji pojazdów został wysłany.", ephemeral=True)

# --- KOMENDA /DODAJ_ZDJECIE ---
@bot.tree.command(name="dodaj_zdjecie", description="Dodaje zdjęcie do oczekującego pojazdu")
@app_commands.describe(link="Link URL do zdjęcia pojazdu")
@app_commands.check(is_allowed_guild)
async def dodaj_zdjecie(interaction: discord.Interaction, link: str):
    data = pending_vehicle_images.get(interaction.user.id)
    if not data:
        return await interaction.response.send_message("❌ Nie masz wypełnionego formularza rejestracji auta!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO vehicles (char_id, brand, plate, color, image_url) VALUES (%s, %s, %s, %s, %s)", 
                (data["cid"], f"{data['brand']} {data['model']}", data["plate"], data["color"], link))
    conn.commit(); cur.close(); conn.close()

    log_chan = interaction.guild.get_channel(ID_KANAL_POJAZD_LOG)
    if log_chan:
        emb_log = discord.Embed(title="✅ POJAZD ZAREJESTROWANY", color=discord.Color.green(), timestamp=datetime.now())
        emb_log.add_field(name="Marka", value=data["brand"], inline=True)
        emb_log.add_field(name="Model", value=data["model"], inline=True)
        emb_log.add_field(name="Kolor", value=data["color"], inline=True)
        emb_log.add_field(name="Tablice", value=data["plate"], inline=False)
        emb_log.add_field(name="Właściciel", value=interaction.user.mention, inline=False)
        emb_log.set_image(url=link)
        emb_log.set_footer(text="Wydział Komunikacji • Zielona Góra RP")
        await log_chan.send(embed=emb_log)

    del pending_vehicle_images[interaction.user.id]
    await interaction.response.send_message("✅ Zdjęcie zostało dodane!", ephemeral=True)

# --- KOMENDA /DOWOD ---
@bot.tree.command(name="dowod", description="Zarządzaj kartami tożsamości")
@app_commands.choices(opcja=[
    app_commands.Choice(name="Usuń Postać", value="usun"),
    app_commands.Choice(name="Sprawdź Postacie Obywatela", value="sprawdz_innego")
])
@app_commands.check(is_allowed_guild)
async def dowod(interaction: discord.Interaction, opcja: app_commands.Choice[str], obywatel: discord.Member = None):
    verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
    if verified_role and verified_role not in interaction.user.roles:
        return await interaction.response.send_message("❌ Musisz przejść weryfikację!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()

    if opcja.value == "sprawdz_innego":
        if not obywatel:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Wskaż obywatela! Użyj: `!sprawdz-postacie @obywatel`", ephemeral=True)
        
        cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (obywatel.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows:
            return await interaction.response.send_message(f"❌ Obywatel nie posiada dowodu.", ephemeral=True)
        
        embed = discord.Embed(title=f"🪪 Karty Postaci: {obywatel.display_name}", color=discord.Color.blue())
        for r in rows:
            _, _, avatar_url = await get_roblox_user_info(r[1])
            if avatar_url and not embed.thumbnail:
                embed.set_thumbnail(url=avatar_url)
            embed.add_field(name=f"👤 {r[0]}", value=f"• **Roblox:** `{r[1]}`\n• **Pochodzenie:** {r[2]}\n• **Wiek:** {r[3]}\n• **Marzenia:** {r[4]}", inline=False)
        return await interaction.response.send_message(embed=embed, ephemeral=True)

    elif opcja.value == "usun":
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (interaction.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        
        if not rows:
            return await interaction.response.send_message("❌ Nie masz postaci do usunięcia.", ephemeral=True)
        
        class DelSelect(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz postać...", options=options)

            async def callback(self, sel_int: discord.Interaction):
                cid, cname = self.values[0].split("|")

                class ReasonModal(discord.ui.Modal, title="Usuwanie Postaci"):
                    reason = discord.ui.TextInput(label="Podaj powód", style=discord.TextStyle.paragraph, required=True)
                    def __init__(self, char_id, char_name):
                        super().__init__()
                        self.char_id = char_id
                        self.char_name = char_name

                    async def on_submit(self, modal_del_int: discord.Interaction):
                        admin_chan = modal_del_int.guild.get_channel(ID_KANAL_ADMIN_USUN)
                        if admin_chan:
                            msg = f"⚠️ **Wniosek o usunięcie postaci**\n**Gracz:** {modal_del_int.user.mention}\n**Postać:** {self.char_name}\n**Powód:** {self.reason.value}"
                            await admin_chan.send(content=msg, view=AdminDeleteView(modal_del_int.user.id, self.char_id, self.char_name))
                            await modal_del_int.response.send_message("✅ Wysłano wniosek do administracji.", ephemeral=True)
                        else:
                            await modal_del_int.response.send_message("❌ Brak kanału administracyjnego.", ephemeral=True)

                await sel_int.response.send_modal(ReasonModal(int(cid), cname))

        options = [discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in rows]
        view = discord.ui.View()
        view.add_item(DelSelect(options))
        await interaction.response.send_message("Wybierz tożsamość:", view=view, ephemeral=True)

# --- KOMENDA TEKSTOWA !sprawdz-postacie ---
@bot.command(name="sprawdz-postacie")
async def sprawdz_postacie_txt(ctx, member: discord.Member = None):
    if ALLOWED_GUILD_ID != 0 and ctx.guild.id != ALLOWED_GUILD_ID: return
    target = member or ctx.author
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (target.id,))
    rows = cur.fetchall(); cur.close(); conn.close()
    if not rows:
        return await ctx.send(f"❌ Użytkownik nie posiada zarejestrowanych postaci.")
    
    embed = discord.Embed(title=f"🪪 Karty Postaci: {target.display_name}", color=discord.Color.blue())
    for r in rows:
        _, _, avatar_url = await get_roblox_user_info(r[1])
        if avatar_url and not embed.thumbnail:
            embed.set_thumbnail(url=avatar_url)
        embed.add_field(name=f"👤 {r[0]}", value=f"• **Roblox:** `{r[1]}`\n• **Pochodzenie:** {r[2]}\n• **Wiek:** {r[3]}\n• **Marzenia:** {r[4]}", inline=False)
    await ctx.send(embed=embed)

# --- KOMENDA /POJAZD ---
@bot.tree.command(name="pojazd", description="Zarządzaj pojazdami")
@app_commands.choices(opcja=[
    app_commands.Choice(name="Zmień Dane", value="edit"),
    app_commands.Choice(name="Sprawdź Pojazdy Obywatela", value="list_innego")
])
@app_commands.check(is_allowed_guild)
async def pojazd(interaction: discord.Interaction, opcja: app_commands.Choice[str], obywatel: discord.Member = None):
    verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
    if verified_role and verified_role not in interaction.user.roles:
        return await interaction.response.send_message("❌ Musisz przejść weryfikację!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()

    if opcja.value == "list_innego":
        if not obywatel:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Wskaż obywatela!", ephemeral=True)
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (obywatel.id,))
        chars = cur.fetchall()
        embed = discord.Embed(title=f"🚘 Flota: {obywatel.display_name}", color=discord.Color.green())
        for cid, cname in chars:
            cur.execute("SELECT brand, plate, color, image_url FROM vehicles WHERE char_id = %s", (cid,))
            v_rows = cur.fetchall()
            v_txt = "\n".join([f"• 🚗 **{v[0]}** | Rej: `{v[1]}` | Kolor: {v[2]}" for v in v_rows]) if v_rows else "Brak aut."
            embed.add_field(name=f"Postać: {cname}", value=v_txt, inline=False)
        cur.close(); conn.close()
        return await interaction.response.send_message(embed=embed, ephemeral=True)

    elif opcja.value == "edit":
        cur.execute("SELECT v.id, v.brand, v.plate FROM vehicles v JOIN characters c ON v.char_id = c.id WHERE c.user_id = %s", (interaction.user.id,))
        vehs = cur.fetchall()
        if not vehs:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Nie posiadasz pojazdów.", ephemeral=True)

        class EditModal(discord.ui.Modal, title="Edycja Pojazdu"):
            nr = discord.ui.TextInput(label="Nowa Rejestracja", required=False)
            nk = discord.ui.TextInput(label="Nowy Kolor", required=False)
            def __init__(self, vid):
                super().__init__()
                self.vid = vid

            async def on_submit(self, modal_e_int: discord.Interaction):
                c = get_db_conn(); cu = c.cursor()
                if self.nr.value:
                    cu.execute("UPDATE vehicles SET plate = %s WHERE id = %s", (self.nr.value.upper(), self.vid))
                if self.nk.value:
                    cu.execute("UPDATE vehicles SET color = %s WHERE id = %s", (self.nk.value, self.vid))
                c.commit(); cu.close(); c.close()
                await modal_e_int.response.send_message("✅ Zaktualizowano.", ephemeral=True)

        class EditSel(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz auto...", options=options)
            async def callback(self, sel_e_int: discord.Interaction):
                await sel_e_int.response.send_modal(EditModal(int(self.values[0])))

        v = discord.ui.View()
        v.add_item(EditSel([discord.SelectOption(label=f"{r[1]} [{r[2]}]", value=str(r[0])) for r in vehs]))
        cur.close(); conn.close()
        await interaction.response.send_message("Wybierz auto do edycji:", view=v, ephemeral=True)

# --- KOMENDA /MANDAT ---
@bot.tree.command(name="mandat", description="Wystawia mandat")
@app_commands.check(is_allowed_guild)
async def mandat(interaction: discord.Interaction, wystawiajacy: discord.Member, otrzymujacy: discord.Member):
    if interaction.guild.get_role(ID_ROLA_MANDAT) not in interaction.user.roles:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    class MModal(discord.ui.Modal, title="Mandat"):
        k = discord.ui.TextInput(label="Kwota (ZŁ)")
        p = discord.ui.TextInput(label="Powód", style=discord.TextStyle.paragraph)

        async def on_submit(self, modal_m_int: discord.Interaction):
            try: kwota_val = int(self.k.value)
            except: return await modal_m_int.response.send_message("❌ Błędna kwota.", ephemeral=True)
            
            e = discord.Embed(title="🚨 MANDAT", color=discord.Color.red(), timestamp=datetime.now())
            e.add_field(name="Funkcjonariusz", value=wystawiajacy.mention, inline=True)
            e.add_field(name="Obywatel", value=otrzymujacy.mention, inline=True)
            e.add_field(name="Kwota", value=f"{kwota_val:,} ZŁ".replace(",", " "), inline=False)
            e.add_field(name="Powód", value=f"```{self.p.value}```", inline=False)
            e.set_footer(text="Policja • Zielona Góra RP")
            await modal_m_int.guild.get_channel(ID_KANAL_MANDAT).send(content=f"{otrzymujacy.mention}", embed=e)
            await modal_m_int.response.send_message("✅ Wystawiono mandat.", ephemeral=True)

    await interaction.response.send_modal(MModal())

# --- KOMENDA /WYROK ---
@bot.tree.command(name="wyrok", description="Wystawia wyrok")
@app_commands.check(is_allowed_guild)
async def wyrok(interaction: discord.Interaction, wystawiajacy: discord.Member, otrzymujacy: discord.Member):
    if interaction.guild.get_role(ID_ROLA_MANDAT) not in interaction.user.roles: 
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    class WyrokModal(discord.ui.Modal, title="Wyrok Sądowy"):
        k = discord.ui.TextInput(label="Kara Pieniężna (ZŁ)")
        m = discord.ui.TextInput(label="Miesiące")
        z = discord.ui.TextInput(label="Zarzuty", style=discord.TextStyle.paragraph)

        async def on_submit(self, modal_w_int: discord.Interaction):
            try: kwota_val = int(self.k.value)
            except: return await modal_w_int.response.send_message("❌ Błędna kwota.", ephemeral=True)
            try: miesiace_val = int(self.m.value)
            except: return await modal_w_int.response.send_message("❌ Błędne miesiące.", ephemeral=True)

            e = discord.Embed(title="🚨 WYROK SĄDOWY", color=discord.Color.red(), timestamp=datetime.now())
            e.add_field(name="Sędzia", value=wystawiajacy.mention, inline=True)
            e.add_field(name="Skazany", value=otrzymujacy.mention, inline=True)
            e.add_field(name="Grzywna", value=f"{kwota_val:,} ZŁ".replace(",", " "), inline=True)
            e.add_field(name="Odsiadka", value=f"{miesiace_val} miesięcy", inline=True)
            e.add_field(name="Zarzuty", value=f"```\n{self.z.value}\n```", inline=False)
            e.set_footer(text="Sąd • Zielona Góra RP")

            channel = modal_w_int.guild.get_channel(ID_KANAL_WYROK)
            if channel:
                await channel.send(content=f"{otrzymujacy.mention}", embed=e)
                await modal_w_int.response.send_message("✅ Wyrok wystawiony.", ephemeral=True)
            else:
                await modal_w_int.response.send_message("❌ Brak kanału wyroków.", ephemeral=True)

    await interaction.response.send_modal(WyrokModal())

# --- KOMENDA /BAN ---
@bot.tree.command(name="ban", description="Rejestruje blokadę")
@app_commands.check(is_allowed_guild)
async def ban(interaction: discord.Interaction):
    if interaction.guild.get_role(ID_ROLA_BAN) not in interaction.user.roles:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    class BModal(discord.ui.Modal, title="Blokada Roblox"):
        n = discord.ui.TextInput(label="Nick Roblox")
        z = discord.ui.TextInput(label="Powód")
        i = discord.ui.TextInput(label="Czas")
        d = discord.ui.TextInput(label="Dowody", required=False)

        async def on_submit(self, modal_b_int: discord.Interaction):
            e = discord.Embed(title="🔨 Blokada Serwerowa", color=discord.Color.dark_red(), timestamp=datetime.now())
            e.add_field(name="👤 Roblox", value=self.n.value, inline=True)
            e.add_field(name="👮 Wystawił", value=modal_b_int.user.mention, inline=True)
            e.add_field(name="⏳ Czas", value=self.i.value, inline=True)
            e.add_field(name="📝 Powód", value=self.z.value, inline=False)
            if self.d.value: e.add_field(name="🔗 Dowody", value=self.d.value, inline=False)
            e.set_footer(text="Administracja • Zielona Góra RP")
            await modal_b_int.guild.get_channel(ID_KANAL_BAN).send(embed=e)
            await modal_b_int.response.send_message("✅ Zarejestrowano blokadę.", ephemeral=True)

    await interaction.response.send_modal(BModal())

@bot.event
async def on_ready():
    await bot.change_presence(status=discord.Status.online, activity=discord.CustomActivity(name="Zielona Góra RP"))
    print(f"✅ Bot Zielona Góra RP zalogowany jako {bot.user}")

bot_token = os.getenv("DISCORD") or os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN")
if not bot_token:
    raise ValueError("Brak tokenu bota w zmiennych środowiskowych Railway!")

bot.run(bot_token)

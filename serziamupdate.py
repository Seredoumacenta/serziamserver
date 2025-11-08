
       
#!/usr/bin/env python3
"""
ASTERISK MANAGER - Version Service System
Système de gestion professionnel avec gestion par service systemd
"""

import os
import sys
import sqlite3
import hashlib
import hmac
import subprocess
import time
from datetime import datetime, timedelta
import string
import random

# =============================================================================
# CONFIGURATION GLOBALE
# =============================================================================

class Config:
    DB_PATH = "/home/vps/asterisk/asterisk.db"
    SECRET_SEED = "asterisk_secure_deterministic_v1"
    ASTERISK_CONFIG_DIR = "/etc/asterisk"
    VENV_PATH = "/home/vps/asterisk"
    
    # Configuration des extensions
    EXTENSION_PREFIX = "601"
    EXTENSION_LENGTH = 9

# =============================================================================
# SYSTÈME D'AFFICHAGE FORCÉ
# =============================================================================

class Terminal:
    """Gestionnaire d'affichage terminal avec flush forcé"""
    
    @staticmethod
    def print(message, end='\n', flush=True):
        sys.stdout.write(message + end)
        if flush:
            sys.stdout.flush()
    
    @staticmethod
    def input(prompt):
        Terminal.print(prompt, end='', flush=True)
        return sys.stdin.readline().strip()
    
    @staticmethod
    def clear():
        os.system('clear')
        sys.stdout.flush()

class Logger:
    """Système de logging avec affichage forcé"""
    
    @staticmethod
    def info(message):
        Terminal.print(f"ℹ️  {message}")
    
    @staticmethod
    def success(message):
        Terminal.print(f"✅ {message}")
    
    @staticmethod
    def error(message):
        Terminal.print(f"❌ {message}")
    
    @staticmethod
    def warning(message):
        Terminal.print(f"⚠️  {message}")
    
    @staticmethod
    def debug(message):
        Terminal.print(f"🔍 {message}")
    
    @staticmethod
    def title(message):
        Terminal.print(f"\n🎯 {message}")
        Terminal.print("=" * 60)

# =============================================================================
# INSTALLATEUR AUTOMATIQUE SYSTÈME AVEC SERVICE SYSTEMD
# =============================================================================

class SystemInstaller:
    """Installateur automatique avec gestion des services systemd"""
    
    @staticmethod
    def check_and_install_packages():
        """Vérifier et installer les paquets nécessaires"""
        Logger.info("Vérification des paquets système...")
        
        required_packages = {
            'asterisk': 'Asterisk PBX',
            'iptables-persistent': 'Règles iptables persistantes',
            'ufw': 'Firewall simplifié',
            'sqlite3': 'Base de données SQLite',
        }
        
        missing_packages = []
        
        for package, description in required_packages.items():
            try:
                result = subprocess.run(
                    ['dpkg', '-l', package], 
                    capture_output=True, 
                    text=True
                )
                if result.returncode != 0:
                    missing_packages.append((package, description))
                    Logger.warning(f"{package} ({description}) - Manquant")
                else:
                    Logger.success(f"{package} ({description}) - Installé")
            except Exception as e:
                Logger.error(f"Erreur vérification {package}: {e}")
        
        if missing_packages:
            Logger.info(f"Installation de {len(missing_packages)} paquet(s) manquant(s)...")
            return SystemInstaller.install_packages(missing_packages)
        else:
            Logger.success("Tous les paquets nécessaires sont installés")
            return True
    
    @staticmethod
    def install_packages(missing_packages):
        """Installer les paquets manquants"""
        try:
            Logger.info("Mise à jour des dépôts...")
            subprocess.run(['apt', 'update'], check=True, capture_output=True)
            
            packages_to_install = [pkg[0] for pkg in missing_packages]
            Logger.info(f"Installation: {', '.join(packages_to_install)}")
            
            # Installation non-interactive pour iptables-persistent
            env = os.environ.copy()
            env['DEBIAN_FRONTEND'] = 'noninteractive'
            
            subprocess.run(
                ['apt', 'install', '-y'] + packages_to_install,
                check=True,
                capture_output=True,
                env=env
            )
            
            Logger.success("Tous les paquets installés avec succès")
            return True
            
        except subprocess.CalledProcessError as e:
            Logger.error(f"Erreur lors de l'installation: {e}")
            Logger.info("Essayez: sudo apt update && sudo apt install asterisk iptables-persistent ufw sqlite3")
            return False
        except Exception as e:
            Logger.error(f"Erreur inattendue: {e}")
            return False
    
    @staticmethod
    def configure_firewall():
        """Configurer le firewall pour Asterisk avec service UFW"""
        Logger.info("Configuration du firewall UFW...")
        
        asterisk_ports = [
            '5060/tcp',  # SIP TCP
            '5060/udp',  # SIP UDP
            '5061/tcp',  # SIP TLS
            '5061/udp',  # SIP UDP
            '10000:20000/udp',  # RTP
            '5038/tcp',  # AMI
            '8088/tcp',  # HTTP
            '8089/tcp'   # HTTPS
        ]
        
        try:
            # Arrêter UFW pour reconfiguration
            subprocess.run(['ufw', '--force', 'disable'], check=True, capture_output=True)
            subprocess.run(['ufw', '--force', 'reset'], check=True, capture_output=True)
            
            # Configurer les politiques par défaut
            subprocess.run(['ufw', 'default', 'deny', 'incoming'], check=True, capture_output=True)
            subprocess.run(['ufw', 'default', 'allow', 'outgoing'], check=True, capture_output=True)
            
            # Ouvrir les ports Asterisk
            for port in asterisk_ports:
                subprocess.run(['ufw', 'allow', port], check=True, capture_output=True)
                Logger.success(f"Port {port} ouvert")
            
            # Activer UFW
            subprocess.run(['ufw', '--force', 'enable'], check=True, capture_output=True)
            
            # Sauvegarder les règles iptables
            subprocess.run(['netfilter-persistent', 'save'], check=True, capture_output=True)
            
            Logger.success("Firewall UFW configuré avec succès")
            return True
            
        except Exception as e:
            Logger.error(f"Erreur configuration firewall: {e}")
            return False
    
    @staticmethod
    def setup_asterisk():
        """Configuration d'Asterisk avec service systemd"""
        Logger.info("Configuration du service Asterisk...")
        
        try:
            # Créer les répertoires nécessaires
            directories = [
                '/etc/asterisk',
                '/var/log/asterisk', 
                '/var/run/asterisk',
                '/var/spool/asterisk',
                '/var/lib/asterisk'
            ]
            
            for directory in directories:
                os.makedirs(directory, exist_ok=True)
                subprocess.run(['chown', 'asterisk:asterisk', directory], check=True, capture_output=True)
            
            # Configuration minimale d'Asterisk
            basic_config = """
[directories]
astetcdir => /etc/asterisk
astmoddir => /usr/lib/asterisk/modules
astvarlibdir => /var/lib/asterisk
astdbdir => /var/lib/asterisk
astkeydir => /var/lib/asterisk
astdatadir => /var/lib/asterisk
astagidir => /var/lib/asterisk/agi-bin
astspooldir => /var/spool/asterisk
astrundir => /var/run/asterisk
astlogdir => /var/log/asterisk

[options]
verbose = 3
debug = 0
maxfiles = 100000
"""
            
            with open('/etc/asterisk/asterisk.conf', 'w') as f:
                f.write(basic_config)
            
            # Redémarrer et activer le service Asterisk
            subprocess.run(['systemctl', 'daemon-reload'], check=True, capture_output=True)
            subprocess.run(['systemctl', 'enable', 'asterisk'], check=True, capture_output=True)
            subprocess.run(['systemctl', 'start', 'asterisk'], check=True, capture_output=True)
            
            # Attendre que le service soit actif
            time.sleep(3)
            
            # Vérifier le statut du service
            result = subprocess.run(['systemctl', 'is-active', 'asterisk'], capture_output=True, text=True)
            if result.returncode == 0:
                Logger.success("Service Asterisk configuré et démarré avec succès")
                return True
            else:
                Logger.error("Service Asterisk non actif")
                return False
            
        except Exception as e:
            Logger.error(f"Erreur configuration Asterisk: {e}")
            return False
    
    @staticmethod
    def initialize_database():
        """Initialiser la base de données si elle n'existe pas"""
        Logger.info("Initialisation de la base de données...")
        
        try:
            os.makedirs(os.path.dirname(Config.DB_PATH), exist_ok=True)
            
            conn = sqlite3.connect(Config.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS access_codes (
                    id INTEGER PRIMARY KEY,
                    code TEXT UNIQUE NOT NULL,
                    month_year TEXT NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    is_active INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    numero TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    context TEXT DEFAULT "default",
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS system_status (
                    id INTEGER PRIMARY KEY,
                    asterisk_running INTEGER DEFAULT 0,
                    last_checked TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            cursor.execute('INSERT OR IGNORE INTO system_status (id, asterisk_running) VALUES (1, 0)')
            
            conn.commit()
            conn.close()
            
            subprocess.run(['chmod', '755', os.path.dirname(Config.DB_PATH)], check=True, capture_output=True)
            subprocess.run(['chmod', '644', Config.DB_PATH], check=True, capture_output=True)
            
            Logger.success("Base de données initialisée avec succès")
            return True
            
        except Exception as e:
            Logger.error(f"Erreur initialisation base de données: {e}")
            return False
    
    @staticmethod
    def full_system_install():
        """Installation complète du système avec services systemd"""
        Logger.title("INSTALLATION AUTOMATIQUE DU SYSTÈME")
        
        steps = [
            ("Vérification des paquets", SystemInstaller.check_and_install_packages),
            ("Configuration du firewall", SystemInstaller.configure_firewall),
            ("Configuration d'Asterisk", SystemInstaller.setup_asterisk),
            ("Initialisation base de données", SystemInstaller.initialize_database)
        ]
        
        for step_name, step_function in steps:
            Logger.info(f"{step_name}...")
            if step_function():
                Logger.success(f"{step_name} - TERMINÉ")
            else:
                Logger.error(f"{step_name} - ÉCHEC")
                return False
            
            time.sleep(2)
        
        Logger.success("INSTALLATION TERMINÉE AVEC SUCCÈS!")
        Logger.info("Le système est maintenant prêt à être utilisé.")
        return True

# =============================================================================
# VÉRIFICATEUR SYSTÈME AVEC SERVICES
# =============================================================================

class SystemChecker:
    """Vérificateur de l'état du système avec services"""
    
    @staticmethod
    def check_system_requirements():
        """Vérifier les prérequis système"""
        Logger.info("Diagnostic du système...")
        
        checks = [
            ("Système Ubuntu/Debian", SystemChecker._check_ubuntu),
            ("Privilèges root", SystemChecker._check_root),
            ("Connectivité Internet", SystemChecker._check_internet),
            ("Base de données", SystemChecker._check_database),
            ("Service Asterisk", SystemChecker._check_asterisk_service),
            ("Service UFW", SystemChecker._check_ufw_service)
        ]
        
        all_ok = True
        
        for check_name, check_function in checks:
            if check_function():
                Logger.success(check_name)
            else:
                Logger.error(check_name)
                all_ok = False
        
        return all_ok
    
    @staticmethod
    def _check_ubuntu():
        try:
            with open('/etc/os-release', 'r') as f:
                content = f.read().lower()
                return 'ubuntu' in content or 'debian' in content
        except:
            return False
    
    @staticmethod
    def _check_root():
        return os.geteuid() == 0
    
    @staticmethod
    def _check_internet():
        try:
            subprocess.run(['ping', '-c', '1', '8.8.8.8'], 
                         capture_output=True, timeout=5)
            return True
        except:
            return False
    
    @staticmethod
    def _check_database():
        try:
            conn = sqlite3.connect(Config.DB_PATH)
            conn.close()
            return True
        except:
            return False
    
    @staticmethod
    def _check_asterisk_service():
        """Vérifier le service Asterisk avec systemctl"""
        try:
            result = subprocess.run(['systemctl', 'is-active', 'asterisk'], 
                                  capture_output=True, text=True)
            return result.returncode == 0
        except:
            return False
    
    @staticmethod
    def _check_ufw_service():
        """Vérifier le service UFW"""
        try:
            result = subprocess.run(['systemctl', 'is-active', 'ufw'], 
                                  capture_output=True, text=True)
            return result.returncode == 0
        except:
            return False

# =============================================================================
# GESTIONNAIRE ASTERISK AVEC SERVICE SYSTEMD
# =============================================================================

class AsteriskManager:
    """Gestionnaire Asterisk avec service systemd"""
    
    @staticmethod
    def is_running():
        """Vérifier si Asterisk est en cours d'exécution via systemctl"""
        try:
            result = subprocess.run(['systemctl', 'is-active', 'asterisk'], 
                                  capture_output=True, text=True, timeout=5)
            return result.returncode == 0
        except:
            return False
    
    @staticmethod
    def start():
        """Démarrer Asterisk avec service systemd"""
        Logger.info("Démarrage du service Asterisk...")
        try:
            result = subprocess.run(['service', 'asterisk', 'start'], 
                                  capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                # Attendre que le service soit complètement démarré
                for i in range(10):
                    time.sleep(1)
                    if AsteriskManager.is_running():
                        Logger.success("Service Asterisk démarré avec succès")
                        return True
                
                Logger.warning("Service Asterisk démarré mais état incertain")
                return True
            else:
                Logger.error(f"Échec du démarrage: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            Logger.error("Timeout lors du démarrage d'Asterisk")
            return False
        except Exception as e:
            Logger.error(f"Erreur démarrage: {e}")
            return False
    
    @staticmethod
    def stop():
        """Arrêter Asterisk avec service systemd"""
        Logger.info("Arrêt du service Asterisk...")
        try:
            result = subprocess.run(['service', 'asterisk', 'stop'], 
                                  capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                # Attendre que le service soit complètement arrêté
                for i in range(10):
                    time.sleep(1)
                    if not AsteriskManager.is_running():
                        Logger.success("Service Asterisk arrêté avec succès")
                        return True
                
                Logger.warning("Service Asterisk arrêté mais état incertain")
                return True
            else:
                Logger.error(f"Échec de l'arrêt: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            Logger.error("Timeout lors de l'arrêt d'Asterisk")
            return False
        except Exception as e:
            Logger.error(f"Erreur arrêt: {e}")
            return False
    
    @staticmethod
    def restart():
        """Redémarrer Asterisk avec service systemd"""
        Logger.info("Redémarrage du service Asterisk...")
        try:
            result = subprocess.run(['service', 'asterisk', 'restart'], 
                                  capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                # Attendre que le service soit complètement redémarré
                for i in range(10):
                    time.sleep(1)
                    if AsteriskManager.is_running():
                        Logger.success("Service Asterisk redémarré avec succès")
                        return True
                
                Logger.warning("Service Asterisk redémarré mais état incertain")
                return True
            else:
                Logger.error(f"Échec du redémarrage: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            Logger.error("Timeout lors du redémarrage d'Asterisk")
            return False
        except Exception as e:
            Logger.error(f"Erreur redémarrage: {e}")
            return False
    
    @staticmethod
    def reload():
        """Recharger la configuration Asterisk"""
        Logger.info("Rechargement de la configuration Asterisk...")
        try:
            result = subprocess.run(['service', 'asterisk', 'reload'], 
                                  capture_output=True, text=True, timeout=10)
            
            if result.returncode == 0:
                Logger.success("Configuration Asterisk rechargée")
                return True
            else:
                Logger.error(f"Échec rechargement: {result.stderr}")
                return False
                
        except Exception as e:
            Logger.error(f"Erreur rechargement: {e}")
            return False

# =============================================================================
# ALGORITHME DÉTERMINISTE COMMUN
# =============================================================================

class DeterministicCodeGenerator:
    """Générateur déterministe de codes - VERSION SYNCHRONISÉE"""
    
    def __init__(self, secret_seed=Config.SECRET_SEED):
        self.secret_seed = secret_seed
        self.month_names = {
            1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
            5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août", 
            9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre"
        }
    
    def get_current_period(self):
        current_date = datetime.now()
        return f"{current_date.month:02d}-{current_date.year}"
    
    def generate_deterministic_code(self, month_year=None, length=8):
        if month_year is None:
            month_year = self.get_current_period()
        
        hmac_obj = hmac.new(
            self.secret_seed.encode('utf-8'),
            month_year.encode('utf-8'),
            hashlib.sha256
        )
        
        hash_bytes = hmac_obj.digest()
        chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        code_chars = []
        
        for i in range(length):
            byte_val = hash_bytes[i % len(hash_bytes)] + i
            code_chars.append(chars[byte_val % len(chars)])
        
        return ''.join(code_chars)
    
    def get_current_code(self):
        month_year = self.get_current_period()
        return self.generate_deterministic_code(month_year)

# =============================================================================
# GESTIONNAIRE DE CODES MASQUÉS
# =============================================================================

class HiddenAccessCodeManager(DeterministicCodeGenerator):
    
    def __init__(self):
        super().__init__(Config.SECRET_SEED)
    
    def get_current_code_with_expiry(self):
        current_date = datetime.now()
        month_year = self.get_current_period()
        code = self.get_current_code()
        
        if current_date.month == 12:
            next_month = datetime(current_date.year + 1, 1, 1)
        else:
            next_month = datetime(current_date.year, current_date.month + 1, 1)
        
        expires_at = next_month - timedelta(days=1)
        expires_at = expires_at.replace(hour=23, minute=59, second=59)
        
        return code, expires_at
    
    def display_code_status(self):
        current_date = datetime.now()
        code, expires_at = self.get_current_code_with_expiry()
        
        days_remaining = (expires_at - current_date).days
        month_name = self.month_names[current_date.month]
        
        Terminal.print(f"🔐 Code d'accès {month_name} {current_date.year}: *** MASQUÉ ***")
        Terminal.print(f"   Expire le: {expires_at.strftime('%d/%m/%Y')}")
        Terminal.print(f"   Jours restants: {days_remaining}")
        
        return code, expires_at
    
    def validate_code(self, input_code):
        expected_code = self.get_current_code()
        return input_code == expected_code
    
    def is_code_expired(self):
        _, expires_at = self.get_current_code_with_expiry()
        return datetime.now() > expires_at

# =============================================================================
# GESTIONNAIRE D'UTILISATEURS
# =============================================================================

class UserManager:
    
    def generate_phone_number(self):
        try:
            conn = sqlite3.connect(Config.DB_PATH)
            cursor = conn.cursor()
            
            while True:
                random_digits = ''.join(random.choice(string.digits) for _ in range(6))
                phone_number = f"{Config.EXTENSION_PREFIX}{random_digits}"
                
                cursor.execute("SELECT id FROM users WHERE numero = ?", (phone_number,))
                if not cursor.fetchone():
                    conn.close()
                    return phone_number
                    
        except Exception as e:
            Logger.error(f"Erreur génération numéro: {e}")
            return None
    
    def add_user(self, password, context="default"):
        try:
            phone_number = self.generate_phone_number()
            if not phone_number:
                return False
            
            conn = sqlite3.connect(Config.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute(
                "INSERT INTO users (numero, password, context) VALUES (?, ?, ?)",
                (phone_number, password, context)
            )
            
            conn.commit()
            conn.close()
            
            Logger.success(f"Utilisateur ajouté: {phone_number}")
            return phone_number
            
        except Exception as e:
            Logger.error(f"Erreur ajout utilisateur: {e}")
            return False
    
    def list_users(self):
        try:
            conn = sqlite3.connect(Config.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute("SELECT numero, context, created_at FROM users ORDER BY created_at DESC")
            users = cursor.fetchall()
            
            conn.close()
            return users
            
        except Exception as e:
            Logger.error(f"Erreur liste utilisateurs: {e}")
            return []
    
    def delete_user(self, phone_number):
        try:
            conn = sqlite3.connect(Config.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute("DELETE FROM users WHERE numero = ?", (phone_number,))
            conn.commit()
            conn.close()
            
            Logger.success(f"Utilisateur {phone_number} supprimé")
            return True
            
        except Exception as e:
            Logger.error(f"Erreur suppression utilisateur: {e}")
            return False

# =============================================================================
# CONFIGURATEUR ASTERISK
# =============================================================================

class AsteriskConfigurator:
    
    def __init__(self):
        self.user_manager = UserManager()
    
    def configure_asterisk(self):
        Logger.info("Configuration d'Asterisk en cours...")
        
        try:
            os.makedirs(Config.ASTERISK_CONFIG_DIR, exist_ok=True)
            
            self._create_sip_config()
            self._create_extensions_config()
            self._create_pjsip_config()
            
            # Recharger la configuration Asterisk
            AsteriskManager.reload()
            
            Logger.success("Configuration Asterisk terminée")
            return True
            
        except Exception as e:
            Logger.error(f"Erreur configuration Asterisk: {e}")
            return False
    
    def _create_sip_config(self):
        sip_conf = """
[general]
context=default
bindport=5060
bindaddr=0.0.0.0
srvlookup=yes
"""
        
        with open(os.path.join(Config.ASTERISK_CONFIG_DIR, "sip.conf"), "w") as f:
            f.write(sip_conf)
    
    def _create_extensions_config(self):
        extensions_conf = """
[default]
exten => 100,1,Answer()
exten => 100,n,Playback(hello)
exten => 100,n,Hangup()

; Utilisateurs générés automatiquement
"""
        
        users = self.user_manager.list_users()
        for user in users:
            phone_number, context, _ = user
            extensions_conf += f"\nexten => {phone_number},1,Dial(SIP/{phone_number})\n"
        
        with open(os.path.join(Config.ASTERISK_CONFIG_DIR, "extensions.conf"), "w") as f:
            f.write(extensions_conf)
    
    def _create_pjsip_config(self):
        pjsip_conf = """
[transport-udp]
type=transport
protocol=udp
bind=0.0.0.0:5060

"""
        
        users = self.user_manager.list_users()
        for user in users:
            phone_number, context, _ = user
            pjsip_conf += f"""
[{phone_number}]
type=endpoint
context=default
disallow=all
allow=ulaw,alaw
auth={phone_number}
aors={phone_number}

[{phone_number}]
type=auth
auth_type=userpass
password={phone_number}
username={phone_number}

[{phone_number}]
type=aor
max_contacts=1
"""
        
        with open(os.path.join(Config.ASTERISK_CONFIG_DIR, "pjsip.conf"), "w") as f:
            f.write(pjsip_conf)

# =============================================================================
# SYSTÈME DE BLOCAGE PAR CODE D'ACCÈS
# =============================================================================

class AccessControlSystem:
    
    def __init__(self):
        self.code_manager = HiddenAccessCodeManager()
        self.asterisk_manager = AsteriskManager()
    
    def check_access(self):
        if self.code_manager.is_code_expired():
            Terminal.print("🔒 CODE D'ACCÈS EXPIRÉ!")
            Terminal.print("Le serveur est bloqué jusqu'à la saisie du nouveau code.")
            
            self.asterisk_manager.stop()
            
            return self._prompt_for_new_code()
        else:
            Terminal.print("✅ Code d'accès valide")
            return True
    
    def _prompt_for_new_code(self):
        current_date = datetime.now()
        month_year = self.code_manager.get_current_period()
        expected_code = self.code_manager.get_current_code()
        
        Terminal.print(f"\n📅 Période: {current_date.strftime('%B %Y')}")
        Terminal.print("💡 Le code d'accès du nouveau mois a été généré automatiquement")
        Terminal.print("🔐 Veuillez saisir le code d'accès pour débloquer le système:")
        
        attempts = 3
        while attempts > 0:
            try:
                entered_code = Terminal.input("Code d'accès: ").strip().upper()
                
                if self.code_manager.validate_code(entered_code):
                    Terminal.print("✅ Code correct! Déblocage du système...")
                    
                    if self.asterisk_manager.start():
                        Terminal.print("✅ Système débloqué et Asterisk redémarré")
                        return True
                    else:
                        Terminal.print("❌ Erreur lors du redémarrage d'Asterisk")
                        return False
                else:
                    attempts -= 1
                    if attempts > 0:
                        Terminal.print(f"❌ Code incorrect. Il vous reste {attempts} tentative(s).")
                    else:
                        Terminal.print("❌ Trop de tentatives échouées. Le système reste bloqué.")
                        return False
                        
            except KeyboardInterrupt:
                Terminal.print("\n❌ Saisie annulée. Le système reste bloqué.")
                return False
        
        return False

# =============================================================================
# INTERFACE UTILISATEUR COMPLÈTE
# =============================================================================

class CompleteMenuManager:
    
    def __init__(self):
        self.code_manager = HiddenAccessCodeManager()
        self.user_manager = UserManager()
        self.asterisk_manager = AsteriskManager()
        self.configurator = AsteriskConfigurator()
        self.access_control = AccessControlSystem()
    
    def show_header(self):
        Terminal.clear()
        Terminal.print("╔══════════════════════════════════════════════════════════════╗")
        Terminal.print("║              ASTERISK MANAGER - SERVICE SYSTEMD             ║")
        Terminal.print("║          Gestion par service systemd et UFW                 ║")
        Terminal.print("╚══════════════════════════════════════════════════════════════╝")
        Terminal.print("")
    
    def main_menu(self):
        if not self.access_control.check_access():
            Terminal.print("❌ Accès refusé. Le système est bloqué.")
            return
        
        while True:
            self.show_header()
            
            status = "✅ EN COURS" if self.asterisk_manager.is_running() else "❌ ARRÊTÉ"
            Terminal.print(f"Statut Asterisk: {status}")
            
            self.code_manager.display_code_status()
            
            users = self.user_manager.list_users()
            Terminal.print(f"Utilisateurs configurés: {len(users)}")
            
            Terminal.print(f"\nMENU PRINCIPAL:")
            Terminal.print("1. 🔧 Configuration Asterisk Automatique")
            Terminal.print("2. 👥 Gestion des utilisateurs")
            Terminal.print("3. 📞 Gestion des numéros 601")
            Terminal.print("4. 🚀 Contrôle Asterisk (Start/Stop/Restart)")
            Terminal.print("5. 🔐 Gestion des codes d'accès")
            Terminal.print("6. 🔍 Vérification système")
            Terminal.print("7. ⚙️  Installation/Réparation système")
            Terminal.print("8. 🚪 Quitter")
            
            choice = Terminal.input("\nVotre choix: ")
            
            if choice == "1":
                self.configuration_menu()
            elif choice == "2":
                self.users_menu()
            elif choice == "3":
                self.numbers_menu()
            elif choice == "4":
                self.asterisk_control_menu()
            elif choice == "5":
                self.access_codes_menu()
            elif choice == "6":
                self.system_check_menu()
            elif choice == "7":
                self.system_install_menu()
            elif choice == "8":
                Terminal.print("Au revoir!")
                sys.exit(0)
            else:
                Terminal.print("❌ Choix invalide")
                Terminal.input("Appuyez sur Entrée pour continuer...")
    
    def configuration_menu(self):
        self.show_header()
        Terminal.print("🔧 CONFIGURATION ASTERISK AUTOMATIQUE")
        Terminal.print("")
        
        Terminal.print("Cette configuration va:")
        Terminal.print("✅ Créer les fichiers de configuration Asterisk")
        Terminal.print("✅ Configurer les utilisateurs existants")
        Terminal.print("✅ Recharger la configuration Asterisk")
        Terminal.print("")
        
        confirm = Terminal.input("Confirmer la configuration? (o/N): ").strip().lower()
        
        if confirm == 'o' or confirm == 'oui':
            if self.configurator.configure_asterisk():
                Terminal.print("✅ Configuration terminée avec succès")
            else:
                Terminal.print("❌ Échec de la configuration")
        else:
            Terminal.print("❌ Configuration annulée")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def users_menu(self):
        while True:
            self.show_header()
            Terminal.print("👥 GESTION DES UTILISATEURS")
            Terminal.print("")
            
            users = self.user_manager.list_users()
            if users:
                Terminal.print("Utilisateurs existants:")
                for i, user in enumerate(users, 1):
                    numero, context, created_at = user
                    Terminal.print(f"  {i}. {numero} (Contexte: {context}) - Créé le: {created_at}")
            else:
                Terminal.print("Aucun utilisateur configuré")
            
            Terminal.print(f"\n1. ➕ Ajouter un utilisateur")
            Terminal.print("2. 🗑️  Supprimer un utilisateur")
            Terminal.print("3. 🔄 Reconfigurer Asterisk")
            Terminal.print("0. ↩️  Retour")
            
            choice = Terminal.input("\nVotre choix: ")
            
            if choice == "1":
                self.add_user_menu()
            elif choice == "2":
                self.delete_user_menu(users)
            elif choice == "3":
                self.configurator.configure_asterisk()
                Terminal.print("✅ Asterisk reconfiguré avec les utilisateurs actuels")
                Terminal.input("Appuyez sur Entrée pour continuer...")
            elif choice == "0":
                return
            else:
                Terminal.print("❌ Choix invalide")
                Terminal.input("Appuyez sur Entrée pour continuer...")
    
    def add_user_menu(self):
        self.show_header()
        Terminal.print("➕ AJOUT D'UTILISATEUR")
        Terminal.print("")
        
        password = Terminal.input("Mot de passe pour l'utilisateur: ")
        context = Terminal.input("Contexte [default]: ") or "default"
        
        if password:
            phone_number = self.user_manager.add_user(password, context)
            if phone_number:
                Terminal.print(f"✅ Utilisateur créé: {phone_number}")
                Terminal.print("🔄 Mise à jour de la configuration Asterisk...")
                self.configurator.configure_asterisk()
            else:
                Terminal.print("❌ Erreur lors de la création de l'utilisateur")
        else:
            Terminal.print("❌ Le mot de passe est obligatoire")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def delete_user_menu(self, users):
        if not users:
            Terminal.print("❌ Aucun utilisateur à supprimer")
            Terminal.input("Appuyez sur Entrée pour continuer...")
            return
        
        self.show_header()
        Terminal.print("🗑️  SUPPRESSION D'UTILISATEUR")
        Terminal.print("")
        
        Terminal.print("Utilisateurs existants:")
        for i, user in enumerate(users, 1):
            numero, context, _ = user
            Terminal.print(f"  {i}. {numero}")
        
        try:
            choice = int(Terminal.input("\nNuméro de l'utilisateur à supprimer (0 pour annuler): "))
            if choice == 0:
                return
            
            if 1 <= choice <= len(users):
                phone_number = users[choice-1][0]
                confirm = Terminal.input(f"Confirmer la suppression de {phone_number}? (o/N): ").strip().lower()
                
                if confirm == 'o' or confirm == 'oui':
                    if self.user_manager.delete_user(phone_number):
                        Terminal.print("🔄 Mise à jour de la configuration Asterisk...")
                        self.configurator.configure_asterisk()
                else:
                    Terminal.print("❌ Suppression annulée")
            else:
                Terminal.print("❌ Choix invalide")
        except ValueError:
            Terminal.print("❌ Veuillez entrer un numéro valide")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def numbers_menu(self):
        self.show_header()
        Terminal.print("📞 GESTION DES NUMÉROS 601")
        Terminal.print("")
        
        users = self.user_manager.list_users()
        if users:
            Terminal.print("Numéros 601 attribués:")
            for user in users:
                numero, context, created_at = user
                Terminal.print(f"  📞 {numero} (Contexte: {context})")
        else:
            Terminal.print("Aucun numéro 601 attribué")
        
        Terminal.print(f"\nFormat: {Config.EXTENSION_PREFIX}XXXXXX (9 chiffres)")
        Terminal.print("Génération automatique à chaque nouvel utilisateur")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def asterisk_control_menu(self):
        while True:
            self.show_header()
            Terminal.print("🚀 CONTRÔLE ASTERISK")
            Terminal.print("")
            
            status = "✅ EN COURS" if self.asterisk_manager.is_running() else "❌ ARRÊTÉ"
            Terminal.print(f"Statut actuel: {status}")
            
            Terminal.print(f"\n1. ▶️  Démarrer Asterisk (service start)")
            Terminal.print("2. ⏹️  Arrêter Asterisk (service stop)")
            Terminal.print("3. 🔄 Redémarrer Asterisk (service restart)")
            Terminal.print("4. 🔃 Recharger configuration (service reload)")
            Terminal.print("5. 📊 Statut détaillé")
            Terminal.print("0. ↩️  Retour")
            
            choice = Terminal.input("\nVotre choix: ")
            
            if choice == "1":
                self.asterisk_manager.start()
            elif choice == "2":
                self.asterisk_manager.stop()
            elif choice == "3":
                self.asterisk_manager.restart()
            elif choice == "4":
                self.asterisk_manager.reload()
            elif choice == "5":
                self.show_asterisk_status()
            elif choice == "0":
                return
            else:
                Terminal.print("❌ Choix invalide")
            
            Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def show_asterisk_status(self):
        self.show_header()
        Terminal.print("📊 STATUT DÉTAILLÉ ASTERISK")
        Terminal.print("")
        
        if self.asterisk_manager.is_running():
            Terminal.print("✅ Asterisk est en cours d'exécution")
            
            try:
                result = subprocess.run(['systemctl', 'status', 'asterisk'], 
                                      capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    lines = result.stdout.split('\n')
                    for line in lines[:10]:  # Afficher les 10 premières lignes
                        if line.strip():
                            Terminal.print(f"   {line}")
            except Exception as e:
                Terminal.print(f"❌ Erreur récupération statut: {e}")
        else:
            Terminal.print("❌ Asterisk n'est pas en cours d'exécution")
    
    def access_codes_menu(self):
        while True:
            self.show_header()
            Terminal.print("🔐 GESTION DES CODES D'ACCÈS")
            Terminal.print("")
            
            self.code_manager.display_code_status()
            
            Terminal.print(f"\n1. 🔄 Régénérer le code")
            Terminal.print("2. ✅ Valider un code")
            Terminal.print("3. 🔍 Tester la synchronisation")
            Terminal.print("0. ↩️  Retour")
            
            choice = Terminal.input("\nVotre choix: ")
            
            if choice == "1":
                self.regenerate_code()
            elif choice == "2":
                self.validate_code_menu()
            elif choice == "3":
                self.test_synchronization()
            elif choice == "0":
                return
            else:
                Terminal.print("❌ Choix invalide")
                Terminal.input("Appuyez sur Entrée pour continuer...")
    
    def regenerate_code(self):
        current_date = datetime.now()
        month_year = self.code_manager.get_current_period()
        new_code = self.code_manager.generate_deterministic_code(month_year)
        
        month_name = self.code_manager.month_names[current_date.month]
        Terminal.print(f"✅ Code {month_name} {current_date.year} régénéré (identique)")
        Terminal.print(f"🔐 Code: *** MASQUÉ ***")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def validate_code_menu(self):
        self.show_header()
        Terminal.print("🔐 VALIDATION DE CODE")
        Terminal.print("")
        
        test_code = Terminal.input("Code à valider: ").strip().upper()
        
        if self.code_manager.validate_code(test_code):
            Terminal.print("✅ Code valide!")
        else:
            Terminal.print("❌ Code invalide ou expiré")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def test_synchronization(self):
        self.show_header()
        Terminal.print("🔍 TEST DE SYNCHRONISATION")
        Terminal.print("")
        
        current_code = self.code_manager.get_current_code()
        month_year = self.code_manager.get_current_period()
        regenerated_code = self.code_manager.generate_deterministic_code(month_year)
        
        Terminal.print(f"Période: {month_year}")
        Terminal.print(f"Code généré: *** MASQUÉ ***")
        Terminal.print(f"Code régénéré: *** MASQUÉ ***")
        
        if current_code == regenerated_code:
            Terminal.print("✅ Synchronisation: PARFAITE")
            Terminal.print("   Les deux instances génèrent le même code")
        else:
            Terminal.print("❌ Synchronisation: ÉCHEC")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def system_check_menu(self):
        self.show_header()
        Terminal.print("🔍 VÉRIFICATION SYSTÈME")
        Terminal.print("")
        
        asterisk_ok = self.asterisk_manager.is_running()
        Terminal.print(f"Asterisk: {'✅' if asterisk_ok else '❌'} {'EN COURS' if asterisk_ok else 'ARRÊTÉ'}")
        
        code_expired = self.code_manager.is_code_expired()
        Terminal.print(f"Code d'accès: {'❌ EXPIRÉ' if code_expired else '✅ VALIDE'}")
        
        users = self.user_manager.list_users()
        Terminal.print(f"Utilisateurs: {len(users)} configuré(s)")
        
        try:
            conn = sqlite3.connect(Config.DB_PATH)
            conn.close()
            Terminal.print("Base de données: ✅ ACCESSIBLE")
        except:
            Terminal.print("Base de données: ❌ INACCESSIBLE")
        
        # Vérifier UFW
        try:
            result = subprocess.run(['ufw', 'status'], capture_output=True, text=True)
            if result.returncode == 0:
                Terminal.print("Firewall UFW: ✅ ACTIF")
            else:
                Terminal.print("Firewall UFW: ❌ INACTIF")
        except:
            Terminal.print("Firewall UFW: ❌ INDÉTERMINÉ")
        
        Terminal.print(f"\nStatut global: {'✅ OPÉRATIONNEL' if asterisk_ok and not code_expired else '❌ PROBLÈME'}")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")
    
    def system_install_menu(self):
        self.show_header()
        Terminal.print("⚙️  INSTALLATION ET RÉPARATION SYSTÈME")
        Terminal.print("")
        
        Terminal.print("Options disponibles:")
        Terminal.print("1. 🔍 Vérifier l'état du système")
        Terminal.print("2. 📦 Installer les paquets manquants")
        Terminal.print("3. 🔥 Configurer le firewall UFW")
        Terminal.print("4. 📞 Configurer le service Asterisk")
        Terminal.print("5. 🗄️  Réinitialiser la base de données")
        Terminal.print("6. 🚀 Installation complète automatique")
        Terminal.print("0. ↩️  Retour")
        
        choice = Terminal.input("\nVotre choix: ")
        
        if choice == "1":
            SystemChecker.check_system_requirements()
        elif choice == "2":
            SystemInstaller.check_and_install_packages()
        elif choice == "3":
            SystemInstaller.configure_firewall()
        elif choice == "4":
            SystemInstaller.setup_asterisk()
        elif choice == "5":
            SystemInstaller.initialize_database()
        elif choice == "6":
            SystemInstaller.full_system_install()
        elif choice == "0":
            return
        else:
            Terminal.print("❌ Choix invalide")
        
        Terminal.input("\nAppuyez sur Entrée pour continuer...")

# =============================================================================
# POINT D'ENTRÉE PRINCIPAL
# =============================================================================

def main():
    try:
        # Forcer le mode unbuffered
        sys.stdout.reconfigure(line_buffering=True) if hasattr(sys.stdout, 'reconfigure') else None
        
        Terminal.print("🚀 ASTERISK MANAGER - SERVICE SYSTEMD")
        Terminal.print("   Gestion par service systemd et UFW")
        Terminal.print("=" * 60)
        Terminal.print("")
        
        # Vérifier les prérequis système
        if not SystemChecker.check_system_requirements():
            Terminal.print("")
            Terminal.print("❌ Prérequis système non satisfaits.")
            Terminal.print("🔧 Lancement de l'installation automatique...")
            Terminal.print("")
            
            if not SystemInstaller.full_system_install():
                Terminal.print("")
                Terminal.print("❌ Échec de l'installation automatique")
                Terminal.print("💡 Solutions manuelles:")
                Terminal.print("   1. sudo apt update && sudo apt install asterisk iptables-persistent ufw sqlite3")
                Terminal.print("   2. sudo ufw allow 5060,5061,10000:20000/udp")
                Terminal.print("   3. sudo service asterisk start")
                sys.exit(1)
        
        if os.geteuid() != 0:
            Terminal.print("❌ Ce script doit être exécuté en tant que root")
            Terminal.print("💡 Utilisez: sudo python3 script_systemd.py")
            sys.exit(1)
        
        Terminal.print("")
        Terminal.print("✅ Système prêt!")
        Terminal.print("📞 Démarrage du gestionnaire Asterisk...")
        Terminal.print("")
        
        menu = CompleteMenuManager()
        menu.main_menu()
        
    except KeyboardInterrupt:
        Terminal.print(f"\n⏹️  Arrêt demandé par l'utilisateur")
    except Exception as e:
        Terminal.print(f"❌ Erreur critique: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()

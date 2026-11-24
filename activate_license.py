from getpass import getpass
from aesim.simba import License

status = License.Activate(getpass("SIMBA deployment key (hidden): ").strip())
print(status, "-", License.GetLicenseStatusString())

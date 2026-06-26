/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2024 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "adc.h"
#include "dma.h"
#include "spi.h"
#include "gpio.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "lcd.h"
#include "pic.h"
#include "BMI088driver.h"
#include <stdio.h>
#include <string.h>
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/

/* USER CODE BEGIN PV */

/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */
uint16_t adc_val[1];
float gyro[3], accel[3], temp;
char str_buf[32];
uint8_t imu_ok = 0;

// GBK-encoded Chinese labels (font data in lcdfont.h)
const uint8_t CN_GYRO[]  = {0xCD,0xD3,0xC2,0xDD,0x00};  // 陀螺
const uint8_t CN_ACCEL[] = {0xBC,0xD3,0xCB,0xD9,0x00};  // 加速
const uint8_t CN_TEMP[]  = {0xCE,0xC2,0xB6,0xC8,0x00};  // 温度
const uint8_t CN_VOLT[]  = {0xB5,0xE7,0xD1,0xB9,0x00};  // 电压
const uint8_t CN_STATUS[] = {0xD7,0xB4,0xCC,0xAC,0x00}; // 状态
const uint8_t CN_CHECK[]  = {0xBC,0xEC,0xB2,0xE2,0x00}; // 检测
const uint8_t CN_READY[]  = {0xBE,0xCD,0xD0,0xF7,0x00}; // 就绪
const uint8_t CN_FAIL[]   = {0xCA,0xA7,0xB0,0xDC,0x00}; // 失败
const uint8_t CN_CHECK_WIRING[] = {0xB2,0xE9,0xBD,0xD3,0xCF,0xDF,0x00}; // 接线
/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{
  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_DMA_Init();
  MX_ADC1_Init();
  MX_SPI1_Init();
  MX_SPI2_Init();
  /* USER CODE BEGIN 2 */
  // LCD initialization
  LCD_Init();
  LCD_Fill(0, 0, LCD_W, LCD_H, BLACK);

  // Show title
  LCD_ShowString(10, 2,  (uint8_t *)"BMI088", WHITE, BLACK, 24, 0);
  LCD_ShowChinese(82, 2, (uint8_t *)CN_STATUS, WHITE, BLACK, 24, 0);
  LCD_DrawLine(0, 30, LCD_W, 30, GRAY);

  // ADC calibration and start
  HAL_ADCEx_Calibration_Start(&hadc1, ADC_CALIB_OFFSET, ADC_SINGLE_ENDED);
  HAL_ADC_Start_DMA(&hadc1, (uint32_t *)adc_val, 1);

  // BMI088 IMU initialization (retry max 10 times, ~5 sec timeout)
  {
      uint8_t retry = 0;
      LCD_ShowChinese(20, 50, (uint8_t *)CN_CHECK, YELLOW, BLACK, 24, 0);
      LCD_ShowString(52, 54, (uint8_t *)"...", YELLOW, BLACK, 16, 0);
      while(BMI088_init())
      {
          retry++;
          LCD_ShowString(20, 80, (uint8_t *)"Retry...", RED, BLACK, 16, 0);
          HAL_Delay(500);
          if(retry >= 10)
          {
              LCD_ShowChinese(20, 50, (uint8_t *)CN_FAIL, RED, BLACK, 24, 0);
              LCD_ShowChinese(20, 80, (uint8_t *)CN_CHECK_WIRING, RED, BLACK, 24, 0);
              imu_ok = 0;
              break;
          }
      }
      if(retry < 10)
      {
          imu_ok = 1;
          LCD_ShowChinese(20, 50, (uint8_t *)CN_READY, GREEN, BLACK, 24, 0);
          LCD_ShowString(52, 50, (uint8_t *)"!", GREEN, BLACK, 24, 0);
          LCD_ShowString(20, 80, (uint8_t *)"            ", BLACK, BLACK, 24, 0);
      }
  }
  HAL_Delay(500);

  // --- Draw static labels ONCE (not in loop) ---
  LCD_ShowChinese(4, 38,   (uint8_t *)CN_GYRO,  CYAN, BLACK, 16, 0);
  LCD_ShowString(4, 56,    (uint8_t *)"X:",      WHITE, BLACK, 16, 0);
  LCD_ShowString(4, 74,    (uint8_t *)"Y:",      WHITE, BLACK, 16, 0);
  LCD_ShowString(4, 92,    (uint8_t *)"Z:",      WHITE, BLACK, 16, 0);

  LCD_ShowChinese(4, 115,  (uint8_t *)CN_TEMP,  CYAN, BLACK, 16, 0);
  LCD_ShowChinese(4, 140,  (uint8_t *)CN_VOLT,  CYAN, BLACK, 16, 0);

  LCD_DrawLine(0, 165, LCD_W, 165, GRAY);
  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
    if(imu_ok) {
        BMI088_read(gyro, accel, &temp);
    } else {
        gyro[0] = gyro[1] = gyro[2] = 0;
        accel[0] = accel[1] = accel[2] = 0;
        temp = 0;
    }

    // --- Gyro data (display accel[] per user feedback data swap) ---
    sprintf(str_buf, "%7.1f", accel[0]);
    LCD_ShowString(20, 56, (uint8_t *)str_buf, WHITE, BLACK, 16, 0);
    sprintf(str_buf, "%7.1f", accel[1]);
    LCD_ShowString(20, 74, (uint8_t *)str_buf, WHITE, BLACK, 16, 0);
    sprintf(str_buf, "%7.1f", accel[2]);
    LCD_ShowString(20, 92, (uint8_t *)str_buf, WHITE, BLACK, 16, 0);

    // --- Temperature (value only) ---
    sprintf(str_buf, "%.1f C", temp);
    LCD_ShowString(36, 115, (uint8_t *)str_buf, YELLOW, BLACK, 16, 0);

    // --- ADC pin voltage (3.3V ref, 16-bit) ---
    sprintf(str_buf, "%.2f V", adc_val[0] * 3.3f / 65535.0f);
    LCD_ShowString(36, 140, (uint8_t *)str_buf, GREEN, BLACK, 16, 0);

    HAL_Delay(30);
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Supply configuration update enable
  */
  HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);

  /** Configure the main internal regulator output voltage
  */
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0);

  while(!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_ON;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLM = 2;
  RCC_OscInitStruct.PLL.PLLN = 40;
  RCC_OscInitStruct.PLL.PLLP = 1;
  RCC_OscInitStruct.PLL.PLLQ = 2;
  RCC_OscInitStruct.PLL.PLLR = 2;
  RCC_OscInitStruct.PLL.PLLRGE = RCC_PLL1VCIRANGE_3;
  RCC_OscInitStruct.PLL.PLLVCOSEL = RCC_PLL1VCOWIDE;
  RCC_OscInitStruct.PLL.PLLFRACN = 0;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2
                              |RCC_CLOCKTYPE_D3PCLK1|RCC_CLOCKTYPE_D1PCLK1;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.SYSCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB3CLKDivider = RCC_APB3_DIV2;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_APB1_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_APB2_DIV2;
  RCC_ClkInitStruct.APB4CLKDivider = RCC_APB4_DIV2;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_3) != HAL_OK)
  {
    Error_Handler();
  }
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}

#ifdef  USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
